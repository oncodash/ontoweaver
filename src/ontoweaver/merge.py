""" Information fusion classes managing how to merge two items.
"""
import yaml
import copy
import rdflib
import logging

import networkx as nx;

from datetime import datetime
from collections import OrderedDict
from rdflib.extras.external_graph_libs import rdflib_to_networkx_digraph

from . import base
from . import exceptions
from . import errormanager

logger = logging.getLogger("ontoweaver")

class Merger:
    """Interface for classes merging two member variable of Elements.

    The contract is to take two variables of the same type,
    taken from duplicated base.Elements,
    along with the serialized key used to detect that they are duplicated,
    and decide how to merge them in a single variable.

    This interface fits the requirements of a functor used in a "reduce" functions,
    that will process a list of duplicates by iterating over pairs of candidate elements.
    It is nonetheless compatible with use-casess where a Merger would need to know
    the whole list of duplicates before deciding how to merge them,
    hence the slightly complicated interface.

    The main rationale is that at least the `merge` function is implemented by the inheriting class,
    and decide what parts of the given key, left-hand-side or right-hand-side object is taken into account.
    Indicating what is taken into account is done through the `set` function,
    which stores whatever is of interest in the `self.merged` member variable.

    Passed objects can be of any type in this interface (usually either base.Element subclass
    or regular member variable types, usually a string).

    The merging step actually take place when the `get` function is called,
    after having processed all the duplicates list.

    Since this type of functors may be called at each step of a loop iterating
    over the keys of a duplicates dictionary (see `congregater.Congregater`),
    they need to be reseted after having processed a duplicates list.
    This is done by calling the `reset` function, which should reset the `self.merged` member.

    The default implementation provided by the interface is that `set` stores whatever is passed to it,
    and `get` returns it (hence returning the value stored at the last call of `set`).

    See the `string.UseKey` class for an example of minimal implementation.
    """

    def __init__(self, **kwargs): # TODO error_manager = errormanager.default):
        # FIXME deprecate
        self.error = errormanager.deprecate_raise_errors(**kwargs)

        self.merged = {}

    def __call__(self, key, lhs, rhs):
        """The actuall call interface, this only calls `precheck`, then `merge`.

        Args:
            key: the key that has been used to decide that lhs and rhs were duplicates
            lhs: variable of interest
            rhs: variable of interest
        """

        # logger.debug(f"Call Merger `{type(self).__name__}`")
        self.precheck(key, lhs, rhs)
        try:
            self.merge(key, lhs, rhs)
        except Exception as e:
            logger.error(f"While merging element `{key}`: `{lhs}` with `{rhs}`")
            raise e
        # logger.debug(f"Merger `{type(self).__name__}` called: {self.merged}")

    def precheck(self, key, lhs, rhs) -> None:
        """A function where a subclass may check pre-conditions at each call.

        Args:
            key: the key that has been used to decide that lhs and rhs were duplicates
            lhs: variable of interest
            rhs: variable of interest
        """
        pass

    def reset(self) -> None:
        """Reset the `self.merged` member, to erase whatever state was seen
        while processing the last list of duplicates."""
        # logger.debug(f"Init Merger `{type(self).__name__}`")
        self.merged = None

    def set(self, value) -> None:
        """Save whatever state is of interest in what is passed to `merge`.

        Args:
            value: a state of interest
        """
        self.merged = value

    # @abstractmethod
    def merge(self, key, lhs, rhs) -> None:
        """Get whatever state is of interest in the given key or pair of elements.

        Args:
            key: the key that has been used to decide that lhs and rhs were duplicates
            lhs: variable of interest
            rhs: variable of interest
        """
        raise NotImplementedError

    def get(self):
        """Return the actually merged variable, representing de-duplicated data."""
        # logger.debug(f"Get Merger `{type(self).__name__}`")
        return self.merged


class error_if_called(Merger):

    def __init__(self, **kwargs): # TODO error_manager = errormanager.default):
        super().__init__(**kwargs)
        self.error = errormanager.deprecate_raise_errors(**kwargs)
        self.merged = {}

    def merge(self, key, lhs, rhs):
        self.error(
            f"You asked for this merger not to be called, " \
            f"but it was called on element `{key}`, " \
            f"merging: `{lhs}` and `{rhs}`.",
            exception = exceptions.FusionError)

class ErrorIfCalled(error_if_called):
    def __init__(self, *args, **kwargs):
        logger.warning(f"Class `{__name__}.{self.__class__.__name__}` is deprecated, use `{__name__}.{self.__class__.__bases__[0].__name__}` instead.")
        super().__init__(*args, **kwargs)


class dictry:
    """Mergers operating on dictionaries."""

    class DictryMerger(Merger):
        """Interface for Mergers operating on dictionaries.

        Basically implements `precheck` with asserting that key is a base.Element
        and lhs & rhs are dict.
        """

        # def __init__(self, error_manager = errormanager.default):
        # <TODO update when deprecated>
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            # </ update when deprecated>

            self.merged = {}

        def precheck(self, key, lhs: dict[str,str], rhs: dict[str,str]) -> None:
            assert(issubclass(type(key), base.Element))
            assert(isinstance(lhs, dict))
            assert(isinstance(rhs, dict))

        def set(self, value: dict[str,str]) -> None:
            assert(isinstance(value, dict))
            self.merged = value

        # @abstractmethod
        def merge(self, key, lhs: dict[str,str], rhs: dict[str,str]) -> dict[str,str]:
            raise NotImplementedError

        def get(self) -> dict[str,str]:
            return self.merged

        def reset(self):
            self.merged = {}


    class per_property(DictryMerger):
        # def __init__(self, properties: dict[str,Merger] = None, default_key = '*', error_manager = errormanager.default):
        # <TODO update when deprecated>
        def __init__(self, properties: dict[str,Merger] = None, default_key = '*', **kwargs):
            super().__init__(**kwargs)
            # </ update when deprecated>

            if not properties:
                logger.warning(f"You did not indicate any `properties` in `{self.__class__.__name__}`.")
                self.pmergers = {}
            else:
                self.pmergers = properties

            self.default_key = default_key
            if self.default_key not in self.pmergers.keys():
                logger.warning(
                    f"You did not indicate a default property merger in `{self.__class__.__name__}`. I have default_key: `{default_key}`, and properties: {properties}.")

            # "Specified" properties (defined by the user).
            self.specified = set(self.pmergers.keys()).difference(self.default_key)

        def add(self, property_name, merger):
            self.pmergers[property_name] = merger

        def reset(self):
            self.merged = {}
            for p,m in self.pmergers.items():
                m.reset()


        def _pmerge(self, p, lhs, rhs = None):
            if not rhs:
                rhs = lhs

            try:
                self.pmergers[p].merge(p, lhs[p], rhs[p])
            except Exception as e:
                logger.error(f"While merging property `{p}`: `{lhs[p]}` with `{rhs[p]}`")
                raise e

            # Results is store in the merger, we get it.
            v = self.pmergers[p].get()
            self.merged[p] = v
            logger.debug(f"        {self.merged}")

        def merge(self, key, lhs: dict[str,str], rhs: dict[str,str]) -> dict[str,str]:
            logger.debug(f"{self.__class__.__name__}({ {k:type(v).__name__ for k,v in self.pmergers.items()} })")
            logger.debug(f"Call merge({key}, {lhs}, {rhs}):")
            logger.debug(f"  specified: {self.specified}")

            unspecified = set(lhs.keys()).union(set(rhs.keys())).difference(self.specified)
            if not unspecified and self.default_key not in self.pmergers:
                self.error(
                    f"You did not defined a merger for property `{p}`,"\
                     " please define an explicit or a default one"\
                    f" (with '{self.default_key}').",
                    exception = exceptions.FusionConfigurationError)

            # Copy the default merger for all unspecified keys.
            logger.debug(f"  unspecified: {unspecified}")
            for p in unspecified:
                if p not in self.pmergers:
                    # Copy to keep the state
                    # (that may be useful for some mergers).
                    self.pmergers[p] = copy.deepcopy(self.pmergers[self.default_key])

            for p in self.specified.union(unspecified):
                assert p != self.default_key
                logger.debug(f"    property: {p}")
                if p in lhs and p in rhs:
                    # Merge with the defined merger.
                    logger.debug(f"      2-merge: {p} = {type(self.pmergers[p]).__name__}({lhs[p]}, {rhs[p]})")
                    self._pmerge(p, lhs, rhs)
                elif p in lhs and p not in rhs:
                    # Still call the merger, in case it does something
                    # (like raising an error, as with ErrorIfCalled)
                    # but call on lhs only.
                    logger.debug(f"      lhs-merge: {p} = {type(self.pmergers[p]).__name__}({lhs[p]})")
                    self._pmerge(p, lhs)
                elif p not in lhs and p in rhs:
                    # Same, only for rhs.
                    logger.debug(f"      rhs-merge: {p} = {type(self.pmergers[p]).__name__}({rhs[p]})")
                    self._pmerge(p, rhs)
                else: # p not in lhs and p not in rhs
                    continue

    class PerProperty(per_property):
        def __init__(self, *args, **kwargs):
            logger.warning(f"Class `{__name__}.dictry.{self.__class__.__name__}` is deprecated, use `{__name__}.dictry.{self.__class__.__bases__[0].__name__}` instead.")
            super().__init__(*args, **kwargs)


    class as_sets(DictryMerger):
        """Merge dictionaries by removing duplicated values
        and aggregating values that are different in a list.

        returns a string, where all values are joined.
        """

        # def __init__(self, separator = "|", error_manager = errormanager.default):
        # <TODO update when deprecated>
        def __init__(self, separator = "|", **kwargs):
            super().__init__(**kwargs)
            if "reconciliate_sep" in kwargs:
                logger.warning(f"`reconciliate_sep` is deprecated in `Append`, use `separator`.")
                separator = kwargs["reconciliate_sep"]
            # </ update when deprecated>

            self.separator = separator

        def set(self, merged) -> None:
            assert(isinstance(merged, dict))
            assert(isinstance(self.merged, dict))
            for k,v in merged.items():
                e = self.merged.get(k, set())
                if isinstance(v, set):
                    e = e.union(v)
                    self.merged[k] = e
                elif isinstance(v, list):
                    u = set(v)
                    e = e.union(u)
                    self.merged[k] = e
                else: # First encounter.
                    # Can be on a previously joined string.
                    if self.separator in v:
                        u = set(v.split(self.separator))
                    else:
                        u = set((v,))
                    self.merged[k] = u.union(e)

        def merge(self, key, lhs: dict[str,str], rhs: dict[str,str]):
            assert type(lhs) == dict, f"{type(lhs)}"
            self.set(lhs)
            assert type(rhs) == dict, f"{type(rhs)}"
            self.set(rhs)

        def get(self) -> dict:
            merged = {}
            if self.separator:
                for k,v in self.merged.items():
                    assert(isinstance(v, set))
                    # Convert sets as str.
                    merged[k] = self.separator.join(v)
                return merged
            else:
                for k,v in self.merged.items():
                    assert(isinstance(v, set))
                    # Convert sets as list.
                    merged[k] = list(v)
                return merged

    class Append(as_sets):
        def __init__(self, *args, **kwargs):
            logger.warning(f"Class `{__name__}.dictry.{self.__class__.__name__}` is deprecated, use `{__name__}.dictry.{self.__class__.__bases__[0].__name__}` instead.")
            super().__init__(*args, **kwargs)


class string:
    """Mergers operating on strings."""

    class StringMerger(Merger):
        """Interface for Mergers operating on dictionaries.

        Basically implements `precheck` with asserting that key is a base.Element
        and lhs & rhs are str.
        """
        # def __init__(self, error_manager = errormanager.default):
        # <TODO update when deprecated>
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            # </ update when deprecated>

            self.merged = {}

        def precheck(self, key, lhs: str, rhs: str):
            assert(issubclass(type(key), base.Element))
            assert(isinstance(lhs, str))
            assert(isinstance(rhs, str))

        # @abstractmethod
        def merge(self, key, lhs: str, rhs: str) -> str:
            raise NotImplementedError

        def get(self) -> str:
            return str(self.merged)


    class function(StringMerger):

        # def __init__(self, binary_function = None, unary_function = lambda x:x, error_manager = errormanager.default):
        # <TODO update when deprecated>
        def __init__(self, binary_function = None, unary_function = lambda x:x, **kwargs):
            super().__init__(**kwargs)
            # </ update when deprecated>

            # FIXME implement function loading for fusion config
            if not binary_function:
                msg = f"merge.{self.__class__.__name__} needs at least one binary function to works."
                logger.error(msg)
                raise exceptions.FusionConfigurationError(msg)
            self.bf = binary_function
            self.uf = unary_function

        def merge(self, key, lhs: str, rhs: str) -> str:
            self.set( self.bf( self.uf(lhs), self.uf(rhs)) )

    class Function(function):
        def __init__(self, *args, **kwargs):
            logger.warning(f"Class `{__name__}.string.{self.__class__.__name__}` is deprecated, use `{__name__}.string.{self.__class__.__bases__[0].__name__}` instead.")
            super().__init__(*args, **kwargs)


    class use_key(StringMerger):
        """Use the key when merging"""
        def merge(self, key, lhs: str, rhs: str) -> str:
            self.set(key)

    class UseKey(use_key):
        def __init__(self, *args, **kwargs):
            logger.warning(f"Class `{__name__}.string.{self.__class__.__name__}` is deprecated, use `{__name__}.string.{self.__class__.__bases__[0].__name__}` instead.")
            super().__init__(*args, **kwargs)


    class use_first(StringMerger):
        """Use the first (leftmost) seen object when merging"""
        def merge(self, key, lhs: str, rhs: str) -> str:
            self.set(lhs)

    class UseFirst(use_first):
        def __init__(self, *args, **kwargs):
            logger.warning(f"Class `{__name__}.string.{self.__class__.__name__}` is deprecated, use `{__name__}.string.{self.__class__.__bases__[0].__name__}` instead.")
            super().__init__(*args, **kwargs)


    class use_last(StringMerger):
        """Use the last (rightmost) seen object when merging"""
        def merge(self, key, lhs: str, rhs: str) -> str:
            self.set(rhs)

    class UseLast(use_last):
        def __init__(self, *args, **kwargs):
            logger.warning(f"Class `{__name__}.string.{self.__class__.__name__}` is deprecated, use `{__name__}.string.{self.__class__.__bases__[0].__name__}` instead.")
            super().__init__(*args, **kwargs)


    class ensure_identical(StringMerger):
        """If the merged values are not all identical, raise a exceptions.FusionError.
        If no error is raised, the last seen value is returned."""
        # def __init__(self, error_manager = errormanager.default):
        # <TODO update when deprecated>
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            # </ update when deprecated>

            self.merged = {}

        def merge(self, key, lhs: str, rhs: str) -> str:
            if self.merged:
                if self.merged != lhs or self.merged != rhs:
                    raise exceptions.FusionError(f"Merged value `{lhs}`/`{rhs}` not identical to previously seen one: `{self.merged}`.")
            else:
                if lhs != rhs:
                    raise exceptions.FusionError(f"Merged value `{lhs}`/`{rhs}` not identical.`")
            self.set(lhs) # Should be equal to rhs.

    class EnsureIdentical(ensure_identical):
        def __init__(self, *args, **kwargs):
            logger.warning(f"Class `{__name__}.string.{self.__class__.__name__}` is deprecated, use `{__name__}.string.{self.__class__.__bases__[0].__name__}` instead.")
            super().__init__(*args, **kwargs)


    class use_longer(StringMerger):
        """Use the last (rightmost) seen object when merging"""
        # def __init__(self, error_manager = errormanager.default):
        # <TODO update when deprecated>
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            # </ update when deprecated>

            self.merged = {}

        def merge(self, key, lhs: str, rhs: str) -> str:
            if len(rhs) > len(lhs):
                self.set(rhs)
            else:
                self.set(lhs)

    class UseLonger(use_longer):
        def __init__(self, *args, **kwargs):
            logger.warning(f"Class `{__name__}.string.{self.__class__.__name__}` is deprecated, use `{__name__}.string.{self.__class__.__bases__[0].__name__}` instead.")
            super().__init__(*args, **kwargs)


    class use_shorter(StringMerger):
        """Use the last (rightmost) seen object when merging"""
        # def __init__(self, error_manager = errormanager.default):
        # <TODO update when deprecated>
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            # </ update when deprecated>

            self.merged = {}

        def merge(self, key, lhs: str, rhs: str) -> str:
            if len(rhs) < len(lhs):
                self.set(rhs)
            else:
                self.set(lhs)

    class UseShorter(use_shorter):
        def __init__(self, *args, **kwargs):
            logger.warning(f"Class `{__name__}.string.{self.__class__.__name__}` is deprecated, use `{__name__}.string.{self.__class__.__bases__[0].__name__}` instead.")
            super().__init__(*args, **kwargs)


    class TypeMerger(StringMerger):
        # <TODO update when deprecated>
        def __init__(self, ontology, **kwargs):
            super().__init__(**kwargs)
            # </ update when deprecated>

            self.ontology = ontology


    class specific_type(StringMerger):
        """If the merged values are not all identical, sets the most generic common subtype
        in the ontology hierarchy as the value."""

        # def __init__(self, ontology, error_manager = errormanager.default):
        # <TODO update when deprecated>
        def __init__(self, ontology, **kwargs):
            super().__init__(**kwargs)
            # </ update when deprecated>

            # FIXME handle ontology file loading for fusion config
            self.ontology = ontology

        def merge(self, key, lhs: str, rhs: str) -> str:
            logger.debug(f"Merge of `{lhs}` and` `{rhs}`")

            graph_hierarchy = copy.copy(self.ontology._head_ontology.get_nx_graph())
            if self.ontology._tail_ontologies:
                for onto in self.ontology._tail_ontologies.values():
                    tail_graph = copy.copy(onto.get_nx_graph())
                    graph_hierarchy = nx.compose(tail_graph, graph_hierarchy)

            if self.merged:
                merge = nx.lowest_common_ancestor(graph_hierarchy, self.merged, lhs)
                if merge is None:
                    raise exceptions.FusionError(f" Value `{lhs}` has no common subtype with previously seen one: `{self.merged}`.`")
                self.set(merge)
                self.merged = merge
                logger.debug(f"`{merge}`")

                merge = nx.lowest_common_ancestor(graph_hierarchy, self.merged, rhs)
                if merge is None:
                    raise exceptions.FusionError(f"Value `{rhs}` has no common subtype with previously seen one: `{self.merged}`.`")
                self.set(merge)
                self.merged = merge
                logger.debug(f"`{merge}`")

            else :
                merge = nx.lowest_common_ancestor(graph_hierarchy, lhs, rhs)
                if merge is None:
                    raise exceptions.FusionError(f"Merged value `{lhs}`/`{rhs}` has no common subtype.`")
                self.merged = merge
                self.set(merge)
                logger.debug(f"`{merge}`")

    class SpecificType(specific_type):
        def __init__(self, *args, **kwargs):
            logger.warning(f"Class `{__name__}.string.{self.__class__.__name__}` is deprecated, use `{__name__}.string.{self.__class__.__bases__[0].__name__}` instead.")
            super().__init__(*args, **kwargs)


    class generic_type(StringMerger):
        """If the merged values are not all identical, sets the most specific common supertype
        in the ontology hierarchy as the value."""

        # def __init__(self, ontology, error_manager = errormanager.default):
        # <TODO update when deprecated>
        def __init__(self, ontology, **kwargs):
            super().__init__(**kwargs)
            # </ update when deprecated>

            # FIXME handle ontology file loading for fusion config
            self.ontology = ontology

        def merge(self, key, lhs: str, rhs: str) -> str:
            logger.debug(f"Merge of `{lhs}` and` `{rhs}`")

            graph_hierarchy = copy.copy(self.ontology._head_ontology.get_nx_graph())
            if self.ontology._tail_ontologies:
                for onto in self.ontology._tail_ontologies.values():
                    tail_graph = copy.copy(onto.get_nx_graph())
                    graph_hierarchy = nx.compose(tail_graph, graph_hierarchy)

            if self.merged:
                merge = nx.lowest_common_ancestor(nx.reverse(graph_hierarchy), self.merged, lhs)
                if merge is None:
                    raise exceptions.FusionError(f" Value `{lhs}` has no common subtype with previously seen one: `{self.merged}`.`")
                self.set(merge)
                self.merged = merge
                logger.debug(f"`{merge}`")

                merge = nx.lowest_common_ancestor(nx.reverse(graph_hierarchy), self.merged, rhs)
                if merge is None:
                    raise exceptions.FusionError(f"Value `{rhs}` has no common subtype with previously seen one: `{self.merged}`.`")
                self.set(merge)
                self.merged = merge
                logger.debug(f"`{merge}`")

            else :
                merge = nx.lowest_common_ancestor(graph_hierarchy, lhs, rhs)
                if merge is None:
                    raise exceptions.FusionError(f"Merged value `{lhs}`/`{rhs}` has no common subtype.`")
                self.merged = merge
                self.set(merge)
                logger.debug(f"`{merge}`")

    class GenericType(generic_type):
        def __init__(self, *args, **kwargs):
            logger.warning(f"Class `{__name__}.string.{self.__class__.__name__}` is deprecated, use `{__name__}.string.{self.__class__.__bases__[0].__name__}` instead.")
            super().__init__(*args, **kwargs)


    class ordered_set(StringMerger):
        """Aggregate all seen values, ordered lexicographically.

        returns a string, where all values are joined.

        Internally, this stores values as keys in an OrderedDict,
        and serialize in strings when the value is get.
        """

        # def __init__(self, separator = "|", error_manager = errormanager.default):
        # <TODO update when deprecated>
        def __init__(self, separator = "|", **kwargs):
            super().__init__(**kwargs)
            if "reconciliate_sep" in kwargs:
                logger.warning(f"`reconciliate_sep` is deprecated in `OrderedSet`, use `separator`.")
                separator = kwargs["reconciliate_sep"]
            # </ update when deprecated>

            self.reset()
            self.sep = separator

        def reset(self):
            self.merged = OrderedDict()

        def set(self, value) -> None:
            if isinstance(value, OrderedDict):
                for k in value.keys():
                    # We associate None because OrderedDict
                    # is the closest that we have from a proper OrderedSet
                    # and thus we are only interested in keys.
                    self.merged[k] = None
            else:
                assert isinstance(value, str)
                self.merged[value] = None

        def merge(self, key, lhs: str, rhs: str):
            assert isinstance(lhs, str), f"{type(lhs)}"
            self.set(OrderedDict({k:None for k in lhs.split(self.sep)}))
            assert isinstance(rhs, str), f"{type(rhs)}"
            self.set(OrderedDict({k:None for k in rhs.split(self.sep)}))

        def get(self) -> str:
            return self.sep.join(self.merged.keys())

    class OrderedSet(ordered_set):
        def __init__(self, *args, **kwargs):
            logger.warning(f"Class `{__name__}.string.{self.__class__.__name__}` is deprecated, use `{__name__}.string.{self.__class__.__bases__[0].__name__}` instead.")
            super().__init__(*args, **kwargs)


class date:

    class DateMerger(string.StringMerger):
        # def __init__(self, date_format="%Y-%m-%d %H:%M:%S", error_manager = errormanager.default):
        # <TODO update when deprecated>
        def __init__(self, date_format="%Y-%m-%d %H:%M:%S", **kwargs):
            super().__init__(**kwargs)
            # </ update when deprecated>

            self.merged = {}
            self.date_format = date_format

        def make_dates(self, lhs: str, rhs: str):
            ldate = datetime.strptime(lhs, self.date_format)
            rdate = datetime.strptime(rhs, self.date_format)
            return ldate, rdate

    class earliest(DateMerger):
        def merge(self, key, lhs: str, rhs: str) -> str:
            self.set( min(*(self.make_dates(lhs, rhs)) ))

    class Earliest(earliest):
        def __init__(self, *args, **kwargs):
            logger.warning(f"Class `{__name__}.date.{self.__class__.__name__}` is deprecated, use `{__name__}.date.{self.__class__.__bases__[0].__name__}` instead.")
            super().__init__(*args, **kwargs)

    class latest(DateMerger):
        def merge(self, key, lhs: str, rhs: str) -> str:
            self.set( max(*(self.make_dates(lhs, rhs)) ))

    class Latest(latest):
        def __init__(self, *args, **kwargs):
            logger.warning(f"Class `{__name__}.date.{self.__class__.__name__}` is deprecated, use `{__name__}.date.{self.__class__.__bases__[0].__name__}` instead.")
            super().__init__(*args, **kwargs)

