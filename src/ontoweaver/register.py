import sys
import yaml
import logging
import inspect

from . import exceptions
from . import base
from . import transformer as ow_transformer
from . import serialize

logger = logging.getLogger("ontoweaver")

def transformer(transformer_class):
    """Adds the given transformer class to those available to OntoWeaver.

    The given class should inherit from ontoweaver.base.Transformer

    Example::

        import ontoweaver

        class user_transformer(ontoweaver.base.Transformer):
            def __init__(self, target, target_element_properties, edge=None, columns=None, **kwargs):
                super().__init__(target, target_element_properties, edge, columns, **kwargs)

            def __call__(self, row, i):
                for key in self.columns:
                    yield str(row[key])

        ontoweaver.register.transformer( user_transformer )

        # The mapping can now use "user_transformer" in the transformers list.

    Args:
        transformer_class: The class to add to the ontoweaver.transformer module.
    """

    if not issubclass(transformer_class, base.Transformer):
        logger.error(f"{transformer_class.__name__} should inherit from ontoweaver.base.Transformer.", section="transformer.register", exception = exceptions.InterfaceInheritanceError)
    logger.debug(f"Adding transformer {transformer_class.__name__}")
    setattr(ow_transformer, transformer_class.__name__, transformer_class)


def for_yaml(cls, tag = None, **kwargs):
    """Register the given class into Pyyaml so that
    it can be instantiated from yaml.full_load
    """

    # Subfunction for checking the expected
    # arguments from the class constructor,
    # and extracting them from the YAML sub dict.
    def constructor(loader,node):
        logger.debug(f"YAML node: {node}")
        if isinstance(node, yaml.ScalarNode):
            arg = loader.construct_scalar(node)
            if arg:
                return cls(arg)
            else:
                return cls()
        elif isinstance(node, yaml.SequenceNode):
            # `deep` is undocumented, but necessary.
            args = loader.construct_sequence(node, deep = True)
            if args:
                return cls(*args)
            else:
                return cls()
        else:
            kwargs.update(loader.construct_mapping(node, deep = True))
            logger.debug(f"Given mapping: {kwargs}")

            if kwargs:
                logger.debug(f"\tConstructs: {cls.__name__}(**{kwargs})")
                return cls(**kwargs)
            else:
                logger.debug(f"\tConstructs: {cls.__name__}()")
                return cls()

    # Register the constructor into Pyyaml.
    if tag:
        assert tag[0] == "!", f"`tag` MUST start with an exclamation point `!`."
        yaml_tag = tag
    else:
        yaml_tag = f"!{cls.__name__}"

    logger.debug(f"Class {cls.__name__} is YAML constructible as '{yaml_tag}'")
    yaml.add_constructor(yaml_tag, constructor)

