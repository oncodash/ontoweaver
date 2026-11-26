""" Information fusion features for finding duplicates.
"""

import sys
import yaml
import logging

from alive_progress import alive_bar

from . import base
from . import serialize

logger = logging.getLogger("ontoweaver")

class Congregater:
    """Interface for classes detecting duplicated elements (nodes or edges) in BioCypher's tuple lists.

    Their contract is to produce a dictionary mapping a key to a list of duplicates.
    The key takes the form of a string made from serializing some members of the targeted elements.
    The serialization is delegated to an object of type serialize.Serialize.

    The result of the duplicates congregation is available through the `duplicates` property.

    Derived classes should implement the __call__ method.
    """

    def __init__(self,
        serializer: serialize.Serializer = serialize.all(),
        progress_bar = False,
    ):
        logger.debug(f"Instantiate: Congregater/{type(self).__name__}({serializer},{progress_bar})")
        self.serializer = serializer
        self.duplicates = {}
        self.progress_bar = progress_bar

    def __len__(self):
        return len(self.duplicates)

    def __call__(self, biocypher_tuples):
        """Call interface

        Args:
            biocypher_tuples: a list of tuples in the BioCypher format for nodes and/or edges.
        """
        logger.debug(dir(self))
        if self.progress_bar:
            with alive_bar(len(biocypher_tuples), file=sys.stderr) as progress:
                for e in self.call(biocypher_tuples):
                    yield e
                    progress()
        else:
            for e in self.call(biocypher_tuples):
                yield e

    # @abstractmethod
    def call(self, biocypher_tuples):
        """Call interface

        Args:
            biocypher_tuples: a list of tuples in the BioCypher format for nodes and/or edges.
        """
        raise NotImplementedError


class Congregate(Congregater):
    """A Congregater that detects duplicated elements of the given type (derivatirng from base.Element)."""

    def __init__(self,
        elem_cls: base.Element,
        serializer: serialize.Serializer = serialize.all(),
        progress_bar = False,
        statistics = True,
    ):
        """ Constructor.

        Args:
            elem_cls: the class of the Elements that will be processed.
            serializer: a serialize.Serializer object giving the key on which to detect duplicated elements.
        """
        logger.debug(f"Instantiate: Congregate/{type(self).__name__}({elem_cls},{serializer},{progress_bar},{statistics})")
        # logger.debug(f"Instantiate Congregate {type(self).__name__} for element {elem_cls.__name__} with serializer {type(serializer).__name__}")
        super().__init__(serializer, progress_bar)
        assert(issubclass(elem_cls, base.Element))
        self._elem_cls = elem_cls
        self.statistics = statistics
        self.types_duplicates = {}
        assert hasattr(self, "progress_bar")

    def call(self, biocypher_tuples):
        """Call interface

        Args:
            biocypher_tuples: a list of tuples in the BioCypher format for nodes xor edges.
        """
        logger.debug("Call Congregate...")
        for t in biocypher_tuples:
            elem = self._elem_cls.from_tuple(t, serializer = self.serializer)

            if self.statistics:
                self.types_duplicates[elem.label] = self.types_duplicates.get(elem.label, 0) + 1

            self.duplicates.setdefault(elem, []).append(elem)

            yield elem

        logger.info(f"Congregated {len(self.duplicates)} unique {self._elem_cls.__name__}s.")
        if logger.level == "DEBUG":
            for k,l in self.duplicates.items():
                logger.debug(f"  Key `{k}` => {len(l)} elements")

        if self.types_duplicates:
            logger.info(f"Duplicates for {len(self.types_duplicates.keys())} types:")
            for t,n in self.types_duplicates.items():
                logger.info(f"    `{t}`: {n}")


class serialize_nodes(Congregate):
    """A Congregater that detects duplicated Nodes."""

    def __init__(self,
        key: serialize.Serializer = serialize.all(),
        progress_bar = False,
    ):
        """ Constructor.

        Args:
            serializer: a serialize.Serializer object giving the key on which to detect duplicated Nodes.
        """
        super().__init__(base.Node, key, progress_bar)
        assert hasattr(self, "progress_bar")

class Nodes(serialize_nodes):
    def __init__(self, *args, **kwargs):
        logger.warning(f"Class `{__name__}.{self.__class__.__name__}` is deprecated, use `{__name__}.{self.__class__.__bases__[0].__name__}` instead.")
        super().__init__(*args, **kwargs)


class serialize_edges(Congregate):
    """A Congregater that detects duplicated Edges."""

    def __init__(self,
        key: serialize.Serializer = serialize.all(),
        progress_bar = False,
    ):
        """ Constructor.

        Args:
            serializer: a serialize.Serializer object giving the key on which to detect duplicated Nodes.
        """
        super().__init__(base.GenericEdge, key, progress_bar)

class Edges(serialize_edges):
    def __init__(self, *args, **kwargs):
        logger.warning(f"Class `{__name__}.{self.__class__.__name__}` is deprecated, use `{__name__}.{self.__class__.__bases__[0].__name__}` instead.")
        super().__init__(*args, **kwargs)

