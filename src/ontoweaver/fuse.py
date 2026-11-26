""" Module for fusing two elements.
"""
import yaml
import logging

from . import base
from . import merge

logger = logging.getLogger("ontoweaver")

class Fuser(merge.Merger):
    """Interface for Merger classes merging elements of a given type
    (usually a base.Element subclass).

    A subclass implementing this interface should keep trace of
    which ID was replaced by which one, in the `ID_mapping` dictionary.
    This dictionary may be used to remap the id_source and id_target of
    the related edges, processed later by another Fuser.
    """

    def __init__(self, cls, **kwargs): # TODO error_manager = errormanager.default
        logger.debug(f"Instantiante {type(self).__name__} for class {cls.__name__}:")
        super().__init__(**kwargs) # FIXME when deprecated, remove kwargs for error_manager

        self.merged = {}
        self.cls = cls
        self.ID_mapping = {}


class Members(Fuser):
    """A Fuser that merges base.Element objects, members by members,
    by calling the given sub-Mergers for each members.

    By definition, a merge performed with this class cannot implement
    a processing that depends on the values of other member variables.
    Each merging of member variables is independant.

    For instance, if the fusion that you want to implement decides
    how to merge types based on properties, you will need to implement
    your own subclass of Fuser.
    """

    # FIXME avoid calling methods on all 5 sub mergers each time.

    class Mergers:
        def __init__(self,
             merge_ID    = merge.string.use_key(),
             merge_label = merge.string.use_key(),
             merge_prop  = merge.dictry.as_sets(),
             merge_source= merge.string.ordered_set(),
             merge_target= merge.string.ordered_set()
        ):
            self.ID = merge_ID
            self.label = merge_label
            self.prop = merge_prop
            self.source = merge_source
            self.target = merge_target

    def __init__(self,
        cls,
        merge_ID    = merge.string.use_key(),
        merge_label = merge.string.use_key(),
        merge_prop  = merge.dictry.as_sets(),
        merge_source= merge.string.ordered_set(),
        merge_target= merge.string.ordered_set()
    ):
        """Constructor.

        Takes the class to merge and a merger for each member variable
        of either a Node or an Edge.

         Args:
             cls: either a base.Node or a base.Edge subclass
             merge_ID: the merger used to merge id(s)
             merge_label: the merger used to merge label(s)
             merge_prop: the merger used to merge property(s)
             merge_source: the merger used to merge id_source(s)
             merge_target: the merger used to merge id_target(s)
        """

        super().__init__(cls)

        self.merged = Members.Mergers(merge_ID, merge_label, merge_prop, merge_source, merge_target)
        logger.debug(f"  ID    : {type(self.merged.ID).__name__}")
        logger.debug(f"  label : {type(self.merged.label).__name__}")
        logger.debug(f"  prop  : {type(self.merged.prop).__name__}")

        self.members = {
            "id": None,
            "label": None,
            "properties": {},
        }
        if issubclass(self.cls, base.Edge):
            self.members.update({
                "id_source": None,
                "id_target": None,
            })
            logger.debug(f"  source: {type(self.merged.source).__name__}")
            logger.debug(f"  target: {type(self.merged.target).__name__}")

        self._ID_seen = set()


    def precheck(self, key, lhs, rhs):
        assert issubclass(type(key), base.Element), f"{type(key)}"
        assert issubclass(type(lhs), base.Element), f"{type(lhs)}"
        assert issubclass(type(rhs), base.Element), f"{type(rhs)}"

    def reset(self):
        self.merged.ID.reset()
        self._ID_seen = set()
        self.merged.label.reset()
        self.merged.prop.reset()
        self.merged.source.reset()
        self.merged.target.reset()

    def set(self, mergers) -> None:
        self.merged.ID.set(mergers.ID.merged)
        self.merged.label.set(mergers.label.merged)
        self.merged.prop.set(mergers.prop.merged)

        if issubclass(self.cls, base.Edge):
            self.merged.source.set(mergers.source.merged)
            self.merged.target.set(mergers.target.merged)

    def merge(self, key, lhs: base.Element, rhs: base.Element):
        logger.debug(f"  │ ├ {type(self).__name__}.merge(key=`{key}`, lhs=`{lhs.id}`, rhs=`{rhs.id}`)")
        assert(issubclass(type(lhs), base.Node) and issubclass(type(rhs), base.Node)
               or
               issubclass(type(lhs), base.Edge) and issubclass(type(rhs), base.Edge) )

        self._ID_seen.add(lhs.id)
        self._ID_seen.add(rhs.id)
        self.merged.ID(key, lhs.id, rhs.id)
        self.merged.label(key, lhs.label, rhs.label)
        self.merged.prop(key, lhs.properties, rhs.properties)

        if issubclass(self.cls, base.Edge):
            self.merged.source(key, lhs.id_source, rhs.id_source)
            self.merged.target(key, lhs.id_target, rhs.id_target)

        self.set(self.merged)

    def get(self) -> base.Element:
        # logger.debug(f"     {type(self).__name__}.get()")
        self.members["id"] = self.merged.ID.get()
        # Save the ID mappings we've seen so far.
        for id in self._ID_seen:
            # We do not need to save self-mappings.
            if id != self.members["id"]:
                logger.debug(f"  │ ├ Save ID_mapping: `{id}` => `{self.members['id']}`")
                assert self.members["id"] not in self.ID_mapping.keys()
                self.ID_mapping[id] = self.members["id"]

        self.members["label"] = self.merged.label.get()
        self.members["properties"] = self.merged.prop.get()

        if issubclass(self.cls, base.Edge):
            self.members["id_source"] = self.merged.source.get()
            self.members["id_target"] = self.merged.target.get()

        return self.cls(**(self.members))


class edge_attributes(Members):
    """A Fuser that merges base.Edge, members by members,
    by calling the given sub-Mergers for each members.

    By definition, a merge performed with this class cannot implement
    a processing that depends on the values of other member variables.
    Each merging of member variables is independant.

    For instance, if the fusion that you want to implement decides
    how to merge types based on properties, you will need to implement
    your own subclass of Fuser.
    """
    def __init__(self,
        merge_id    = merge.string.use_key(),
        merge_label = merge.string.use_key(),
        merge_props = merge.dictry.as_sets(),
        merge_source= merge.string.ordered_set(),
        merge_target= merge.string.ordered_set()
    ):
        super().__init__(base.GenericEdge, merge_id, merge_label, merge_props, merge_source, merge_target)

class edge:
    class Members(edge_attributes):
        def __init__(self, *args, **kwargs):
            logger.warning(f"Class `{__name__}.edge.{self.__class__.__name__}` is deprecated, use `{__name__}.{self.__class__.__bases__[0].__name__}` instead.")
            super().__init__(*args, **kwargs)


class node_attributes(Members):
    """A Fuser that merges base.Node, members by members,
    by calling the given sub-Mergers for each members.

    By definition, a merge performed with this class cannot implement
    a processing that depends on the values of other member variables.
    Each merging of member variables is independant.

    For instance, if the fusion that you want to implement decides
    how to merge types based on properties, you will need to implement
    your own subclass of Fuser.
    """
    def __init__(self,
        merge_id    = merge.string.use_key(),
        merge_label = merge.string.use_key(),
        merge_props = merge.dictry.as_sets(),
    ):
        super().__init__(base.Node, merge_id, merge_label, merge_props)

class node:
    class Members(node_attributes):
        def __init__(self, *args, **kwargs):
            logger.warning(f"Class `{__name__}.node.{self.__class__.__name__}` is deprecated, use `{__name__}.{self.__class__.__bases__[0].__name__}` instead.")
            super().__init__(*args, **kwargs)

