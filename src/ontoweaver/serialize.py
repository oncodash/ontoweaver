""" Classes for information fusion, handling unique ID creation.
"""
import yaml
import logging

from . import base
from . import exceptions
from . import make_labels

logger = logging.getLogger("ontoweaver")

class Serializer:
    """Inteface for classes serializing base.Elements by producing a string
    from any part of the state of interest.

    This is used by congregate.Congretater to decide if two elements are duplicates.
    Elements having the same serialization will be considered as duplicates.
    """

    # @abstractmethod
    def __call__(self, elem):
        raise NotImplementedError


class node_id(Serializer):
    """Serialize a Node by using its ID."""
    def __call__(self, node):
        assert(issubclass(type(node), base.Node))
        return node.id

class node_id_label(Serializer):
    """Serialize a Node by using its ID and label."""
    def __init__(self):
        self.id = id()
    def __call__(self, node):
        assert(issubclass(type(node), base.Node))
        return self.id(node) + node.label

class node_all(Serializer):
    """Serialize a Node by using its ID, label and properties."""
    def __init__(self):
        self.idlbl = node_id_label()
    def __call__(self, node):
        assert(issubclass(type(node), base.Node))
        return self.idlbl(node) + str(node.properties)

class node_id_western_name_initials(Serializer):
    def __call__(self, node):
        last,first = node.id.split(", ")
        firsts = first.split()
        result = f"{last},"
        for name in firsts:
            result += f" {name[0]}."
        return result


class node:
    """Serializers operating on base.Node(s)."""

    class ID(node_id):
        def __init__(self, *args, **kwargs):
            logger.warning(f"Class `{__name__}.node.{self.__class__.__name__}` is deprecated, use `{__name__}.{self.__class__.__bases__[0].__name__}` instead.")
            super().__init__(*args, **kwargs)

    class IDLabel(node_id_label):
        def __init__(self, *args, **kwargs):
            logger.warning(f"Class `{__name__}.node.{self.__class__.__name__}` is deprecated, use `{__name__}.{self.__class__.__bases__[0].__name__}` instead.")
            super().__init__(*args, **kwargs)

    class All(node_all):
        def __init__(self, *args, **kwargs):
            logger.warning(f"Class `{__name__}.node.{self.__class__.__name__}` is deprecated, use `{__name__}.{self.__class__.__bases__[0].__name__}` instead.")
            super().__init__(*args, **kwargs)

    class IDWesternNameInitials(node_id_western_name_initials):
        def __init__(self, *args, **kwargs):
            logger.warning(f"Class `{__name__}.node.{self.__class__.__name__}` is deprecated, use `{__name__}.{self.__class__.__bases__[0].__name__}` instead.")
            super().__init__(*args, **kwargs)


class edge_id(Serializer):
    """Serialize an Edge by using its ID."""
    def __call__(self, edge):
        assert(issubclass(type(edge), base.Edge))
        return edge.id

class edge_id_label(Serializer):
    """Serialize an Edge by using its ID and label."""
    def __init__(self):
        self.id = id()
    def __call__(self, edge):
        assert(issubclass(type(edge), base.Edge))
        return self.id(edge) + edge.label

class edge_source_target(Serializer):
    """Serialize an Edge by using its id_source and id_target."""
    def __call__(self, edge):
        assert(issubclass(type(edge), base.Edge))
        return edge.id_source + edge.id_target

class edge_source_target_label(Serializer):
    """Serialize an Edge by using its id_source, id_target and label."""
    def __init__(self):
        self.ST = edge_source_target()
    def __call__(self, edge):
        assert(issubclass(type(edge), base.Edge))
        return self.ST(edge) + edge.label

class edge_all(Serializer):
    """Serialize an Edge by using its id_source, id_target, label and properties."""
    def __init__(self):
        self.idlbl = edge_id_label()
        self.ST = edge_source_target()
    def __call__(self, edge):
        assert(issubclass(type(edge), base.Edge))
        return self.ST(edge) + self.idlbl(edge) + str(edge.properties)


class edge:
    """Serializers operating on base.Edge(s)."""

    class ID(edge_id):
        def __init__(self, *args, **kwargs):
            logger.warning(f"Class `{__name__}.edge.{self.__class__.__name__}` is deprecated, use `{__name__}.{self.__class__.__bases__[0].__name__}` instead.")
            super().__init__(*args, **kwargs)

    class IDLabel(edge_id_label):
        def __init__(self, *args, **kwargs):
            logger.warning(f"Class `{__name__}.edge.{self.__class__.__name__}` is deprecated, use `{__name__}.{self.__class__.__bases__[0].__name__}` instead.")
            super().__init__(*args, **kwargs)

    class SourceTarget(edge_source_target):
        def __init__(self, *args, **kwargs):
            logger.warning(f"Class `{__name__}.edge.{self.__class__.__name__}` is deprecated, use `{__name__}.{self.__class__.__bases__[0].__name__}` instead.")
            super().__init__(*args, **kwargs)

    class SourceTargetLabel(edge_source_target_label):
        def __init__(self, *args, **kwargs):
            logger.warning(f"Class `{__name__}.edge.{self.__class__.__name__}` is deprecated, use `{__name__}.{self.__class__.__bases__[0].__name__}` instead.")
            super().__init__(*args, **kwargs)

    class All(edge_all):
        def __init__(self, *args, **kwargs):
            logger.warning(f"Class `{__name__}.edge.{self.__class__.__name__}` is deprecated, use `{__name__}.{self.__class__.__bases__[0].__name__}` instead.")
            super().__init__(*args, **kwargs)


class id(Serializer):
    """Serialize an Edge or a Node by using its ID."""
    def __init__(self):
        self.nodeid = node_id()
        self.edgeid = edge_id()

    def __call__(self, elem):
        if issubclass(type(elem), base.Node):
            return self.nodeid(elem)
        elif issubclass(type(elem), base.Edge):
            return self.edgeid(elem)
        else:
            assert(issubclass(type(elem), base.Node) or issubclass(type(elem), base.Edge))

class ID(id):
    def __init__(self, *args, **kwargs):
        logger.warning(f"Class `{__name__}.{self.__class__.__name__}` is deprecated, use `{__name__}.{self.__class__.__bases__[0].__name__}` instead.")
        super().__init__(*args, **kwargs)


class id_label(Serializer):
    """Serialize an Edge or a Node by using its ID and label."""
    def __init__(self):
        self.nodeidlbl = node_id_label()
        self.edgeidlbl = edge_id_label()

    def __call__(self, elem):
        if issubclass(type(elem), base.Node):
            return self.nodeidlbl(elem)
        elif issubclass(type(elem), base.Edge):
            return self.edgeidlbl(elem)
        else:
            assert(issubclass(type(elem), base.Node) or issubclass(type(elem), base.Edge))

class IDLabel(id_label):
    def __init__(self, *args, **kwargs):
        logger.warning(f"Class `{__name__}.{self.__class__.__name__}` is deprecated, use `{__name__}.{self.__class__.__bases__[0].__name__}` instead.")
        super().__init__(*args, **kwargs)


class all(Serializer):
    """Serialize a Node or an Edge by using all their members. """
    def __init__(self):
        self.nodeall = node_all()
        self.edgeall = edge_all()

    def __call__(self, elem):
        if issubclass(type(elem), base.Node):
            return self.nodeall(elem)
        elif issubclass(type(elem), base.Edge):
            return self.edgeall(elem)
        else:
            assert(issubclass(type(elem), base.Node) or issubclass(type(elem), base.Edge))

class All(all):
    def __init__(self, *args, **kwargs):
        logger.warning(f"Class `{__name__}.{self.__class__.__name__}` is deprecated, use `{__name__}.{self.__class__.__bases__[0].__name__}` instead.")
        super().__init__(*args, **kwargs)


class per_type(Serializer):
    """Serialize elements by calling different serializers for different types.
    """
    def __init__(self, types = None, default_key = '*'):
        self.default_key = default_key
        if types:
            self.type_to_serializer = types
        else:
            self.type_to_serializer = {self.default_key: id()}

    def __repr__(self):
        return f"per_type{{{self.type_to_serializer}}}"

    def __call__(self, elem):
        for cls,serializer in self.type_to_serializer.items():
            # logger.debug(f"Serialize `{elem.as_tuple()}` of type `{type(elem).__name__}`")
            if elem.label == cls:
                # logger.debug(f"│ with serializer `{serializer}`")
                res = serializer(elem)
                # logger.debug(f"└ as `{res}`")
                return res
        if self.default_key not in self.type_to_serializer.keys():
            raise exceptions.DeclarationError(f"The type of {elem} did not match any key in `SerializePerType`, and you did not indicate a default serialization with a wildcard, add something like `'{self.default_key}': id()` to your `type_to_serializer` argument.")
        # logger.debug(f"│ with serializer `{serializer}`")
        res = self.type_to_serializer[self.default_key](elem)
        # logger.debug(f"└ as `{res}`")
        return res

class PerType(per_type):
    def __init__(self, *args, **kwargs):
        logger.warning(f"Class `{__name__}.{self.__class__.__name__}` is deprecated, use `{__name__}.{self.__class__.__bases__[0].__name__}` instead.")
        super().__init__(*args, **kwargs)


class from_transformer(Serializer):
    def make_transformer(self, transformer_t, fields, **kwargs):
        return transformer_t(
            properties_of=None,
            label_maker = make_labels.SimpleLabelMaker(),
            branching_properties = None,
            columns = fields,
            output_validator = None,
            multi_type_dict = None,
            raise_errors = True,
            **kwargs
        )

    def __init__(self,
            transformer_t,
            fields,
            **kwargs
        ):
            if isinstance(transformer_t, str):
                from . import transformer
                assert hasattr(transformer, transformer_t), f"{dir(transformer)}"
                t = getattr(transformer, transformer_t)
            else:
                assert issubclass(transformer_t, base.Transformer, ), f"{type(transformer_t)}"
                t = transformer_t

            if not isinstance(fields, list):
                fields = [fields]

            self.transform = self.make_transformer(t, fields, **kwargs)


    def __call__(self, elem):
        if issubclass(type(elem), base.Node):
            keys = ["id", "label", "properties"]
        elif issubclass(type(elem), base.Edge):
            keys = ["id", "label", "properties" "id_source", "id_target"]
        else:
            assert issubclass(type(elem), base.Node) or issubclass(type(elem), base.Edge)

        # Put the element members in a row dict.
        row = {}
        for k in keys:
            row[k] = getattr(elem, k)

        # Process the row with the transformer,
        # concatenates the resulting strings.
        serialized = ""
        for value, edge_type, node_type, reverse_edge in self.transform(row,0):
            serialized += value

        assert serialized
        return serialized

class FromTransformer(from_transformer):
    def __init__(self, *args, **kwargs):
        logger.warning(f"Class `{__name__}.{self.__class__.__name__}` is deprecated, use `{__name__}.{self.__class__.__bases__[0].__name__}` instead.")
        super().__init__(*args, **kwargs)

