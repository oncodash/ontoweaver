""" Functions at the root of the ``ontoweaver`` module are high-level functions useful to the end user.

    .. note::
        If you are looking to write your own code calling OntoWeaver,
        those functions are probably the only thing you will need.

    If you want to understand how OntoWeaver works internally, you may start with
    the :func:`ontoweaver.weave` function, and follow the calls from there.
"""

from typing import Tuple
from pathlib import Path
from abc import ABCMeta as ABSTRACT, abstractmethod

import os
import sys
import yaml
import copy
import rdflib
import logging
import pathlib
import warnings

import biocypher

import pandas as pd
from pandera.pandas import errors

from . import base

Node = base.Node
Edge = base.Edge
Transformer = base.Transformer
Adapter = base.Adapter
All = base.All

from . import types
from . import tabular
from . import serialize
from . import congregate
from . import merge
from . import fuse
from . import fusion
from . import exceptions
from . import make_value
from . import make_labels
from . import loader
from . import errormanager
from . import iterative
from . import xml
from . import owl
from . import mapping
from . import ontoweave
from . import owl_to_biocypher
from . import biocypher_to_owl
from . import transformer
from . import register

logger = logging.getLogger("ontoweaver")

__all__ = [
    'tabular',
    'types',
    'transformer',
    'serialize',
    'congregate',
    'merge',
    'fuse',
    'fusion',
    'exceptions',
    'logger',
    'loader',
    'make_value',
    'make_labels',
    'iterative',
    'xml',
    'owl',
    'mapping',
    'base',
    'autoschema',
    'weave',
    'read_table_file',
    'extract_reconciliate_write',
    'load_extract',
    'extract',
    'extract_table',
    'extract_OWL',
    'reconciliate_write',
    'reconciliate',
    'write',
    'validate_input_data',
    'validate_input_data_loaded',
    'ow2bc',
    'ontoweave',
    'owl_to_biocypher',
    'biocypher_to_owl',
]


def extend_autoschema(
    obj,
    existing_schema,
):
    vocab = base.MappingParser
    auto_schema = copy.deepcopy(existing_schema)
    logger.debug(f"\tResolve: {obj}")

    def get_k_attr(obj, k_attr):
        for a in getattr(vocab, k_attr):
            if hasattr(obj, a):
                return getattr(obj, a)
        return None

    if isinstance(obj, base.Transformer):
        if obj.multi_type_dict:
            # This is a type/match mapping.
            logger.debug(f"\t\tmatch mapping on {len(obj.multi_type_dict.items())} items")
            for colval,section in obj.multi_type_dict.items():
                for pred,ptype in section.items():
                    if ptype:
                        t = ptype.__name__
                        logger.debug(f"\t\tseen type: {t}")
                        if pred in vocab.k_target \
                                 + vocab.k_subject_type \
                                 + vocab.k_final_type \
                                 + vocab.k_reverse_edge:
                            auto_schema[t] = auto_schema.get(t, {})

                        if pred in vocab.k_properties:
                            auto_schema[t] = auto_schema.get(t, {})
                            auto_schema[t]["properties"] = auto_schema[t].get("properties", {})
                            for p,v in auto_schema[t]["properties"]:
                                auto_schema[t]["properties"][p] = v

        elif type(get_k_attr(obj, "k_properties")) is str:
            # This is a mono-property mapping.
            t = obj.for_object
            prop = get_k_attr(obj, "k_properties")
            logger.debug(f"\t\tproperty for {t}: {prop}")
            auto_schema[t] = auto_schema.get(t, {})
            auto_schema[t]["properties"] = auto_schema[t].get("properties", {})
            auto_schema[t]["properties"][prop] = "str"

        elif type(get_k_attr(obj, "k_properties")) is list:
            # This is a multi-properties mapping.
            t = obj.for_object
            prop = get_k_attr(obj, "k_properties")
            logger.debug(f"\t\tproperties for: {t}")
            auto_schema[t] = auto_schema.get(t, {})
            auto_schema[t]["properties"] = auto_schema[t].get("properties", {})
            for p in prop:
                logger.debug(f"\t\t\tproperty: {p}")
                auto_schema[t]["properties"][p] = "str"

    elif issubclass(obj, base.Node):
        t = obj.__name__
        logger.debug(f"\t\tnode type: {t}/{t}")
        auto_schema[t] = auto_schema.get(t, {})
        auto_schema[t]["represented_as"] = "node"
        auto_schema[t]["input_label"] = t
        auto_schema[t]["properties"] = auto_schema[t].get("properties", {})
        if obj.final_type:
            ft = obj.final_type.__name__
            auto_schema[t]["final_type"] = ft # To be merged after first pass.

        props = []
        logger.debug(f"\t\t\tgather properties from: {obj.fields()}")
        for trans in obj.fields():
            if trans.properties_of:
                for p,c in trans.properties_of.items():
                    props.append( (p,c) )
            elif trans.branching_properties:
                for p,c in trans.branching_properties:
                    props.append( (p,c) )

        for p,c in props:
            if p not in auto_schema[t]["properties"]:
                auto_schema[t]["properties"][p] = c.__name__
                logger.debug(f"\t\t\tproperty: {p}")

    elif issubclass(obj, base.Edge):
        t = obj.__name__
        logger.debug(f"\t\tedge type: {t}")
        auto_schema[t] = auto_schema.get(t, {})
        auto_schema[t]["represented_as"] = "edge"
        auto_schema[t]["input_label"] = t

        if obj.source_type():
            if obj.source_type().final_type:
                auto_schema[t]["source"] = obj.source_type().final_type.__name__
            else:
                auto_schema[t]["source"] = obj.source_type().__name__

        auto_schema[t]["target"] = []
        for target in obj.target_type():
            if target.final_type:
                auto_schema[t]["target"].append(target.final_type.__name__)
            else:
                auto_schema[t]["target"].append(target.__name__)

        auto_schema[t]["properties"] = auto_schema[t].get("properties", {})
        props = []
        for trans in obj.fields():
            if trans.properties_of:
                for p,c in trans.properties_of.items():
                    props.append( (p,c) )
            elif trans.branching_properties:
                for p,c in trans.branching_properties:
                    props.append( (p,c) )

        for p,c in props:
            if p not in auto_schema[t]["properties"]:
                auto_schema[t]["properties"][p] = c.__name__
                logger.debug(f"\t\t\tproperty: {p}")

    else:
        logger.warning(f"\t\tUnknown type `{obj}`, I'll just ignore it, but you may want to double-check.")

    return auto_schema


def make_autoschema(
    mappings,
    existing_schema = {},
    raise_errors = True
):
    logger.info("Automatically generating a BioCypher schema based on the mappings...")
    for d,m in enumerate(mappings):
        if m == "automap":
            msg = "As of now, I don't know how to handle `automap` with `autoschema`."
            logger.error(msg)
            raise exceptions.ConfigError(msg)

    auto_schema = copy.deepcopy(existing_schema)
    for i,config in enumerate(mappings):

        parser = mapping.YamlParser(
            config,
            validate_output = False,  # Never validate in autoschema.
            raise_errors = raise_errors,
        )
        try:
            _ = parser()
        except Exception as err:
            logger.error(f"While parsing {i}th mapping..")
            raise err

        logger.debug(f"Serializing schema from {i}th mapping")
        for item in parser.declared:
            auto_schema = extend_autoschema(item, auto_schema)

    logger.debug("Collapse final types...")
    sch = copy.deepcopy(auto_schema)
    for t,section in sch.items():
        if "final_type" in section:
            ft = section["final_type"]
            logger.debug(f"\tbackport `{t}` properties into `{ft}`")
            for prop in auto_schema[t]["properties"]:
                auto_schema[ft]["properties"][prop] = "str"
                logger.debug(f"\t\tmerged: {prop}")

            del auto_schema[t]

    # Filter out empty keys.
    logger.debug(f"Checking consistency...")
    sch = copy.deepcopy(auto_schema)
    for t,section in sch.items():
        if not section:
            msg = f"There is no information related to type `{t}`, your mapping has an error."
            logger.error(msg)
            logger.debug(yaml.dump(sch))
            raise exceptions.ConfigError(msg)

        assert "final_type" not in section, f"I should not have `{t}` with 'final_type'"

        for pred,val in section.items():
            if pred == "properties" and val == {}:  # If empty `properties` section.
                del auto_schema[t][pred]
            # We don't remove keys with empty values,
            # because BioCypher needs the complete schema.

    logger.debug("Collapse target multi-types into their common ancestor...")
    sch = copy.deepcopy(auto_schema)
    for t,section in sch.items():
        for pred,val in section.items():
            # logger.debug(f"{pred}: {val} {type(val)}")
            if pred != "target":
                continue
            else:
                if not val:
                    logger.error(f"\tEmpty {pred}: {val}")

                elif not isinstance(val, list):
                    logger.debug(f"\tTarget already set in previous schema with value: `{val}`, skipping.")

                else:
                    assert len(val) > 0
                    # logger.debug(f"{len(val)} : {val}")
                    if len(val) == 1:
                        logger.debug(f"\tThere is only one {pred}:{val}, collapsing.")
                        auto_schema[t][pred] = val[0]
                    else:
                        msg =f"\tI don't know how to make an autoschema with" \
                             f" multiple target types like: {', '.join(val)}." \
                             " Try mapping them all to their common ancestor."
                        logger.error(msg)
                        raise exceptions.AutoSchemaError(msg)

    return auto_schema


def items_dmk(iterable):
    if isinstance(iterable, dict):
        return iterable.items()
    elif isinstance(iterable, str):
        dmk = ontoweave.parse_data_map(iterable)
        return [dmk]
    elif isinstance(iterable, tuple):
        return [iterable]
    else:
        return iterable

def autoschema(
    data_file_to_mapping_file,
    existing_schema = {},
    extended_schema_filename = "extended_schema.yaml",
    overwrite = False,
    raise_errors = True
):
    """Extend an existing_schema with what can be deduced from the given mapping files.

       Args:
           data_file_to_mapping_file: a list of tuples of the form ("filename", "mapping_file", {"parameter":value}).
           existing_schema: a filename the schema file to extend
           extended_schema_filename: the filename to which to write the extended schema
           overwrite: if True, will raise an error if extended_schema_filename already exists
           raise_errors: if True, will stop on any error, if False, will try to proceed anyway

       Returns:
           The extended_schema_filename
    """
    logger.info("Automatically generating a BioCypher schema based on the mappings...")
    mappings = []
    for i,f2m in enumerate(items_dmk(data_file_to_mapping_file)):
        _,with_mapping,_ = get_dmk(f2m)
        if with_mapping == "automap":
            msg = "As of now, I don't know how to handle `automap` with `autoschema`."
            logger.error(msg)
            raise exceptions.ConfigError(msg)
        else:
            logger.debug(f"\twith user file with_mapping: `{with_mapping}`")
            if '"' in with_mapping:
                with_mapping = with_mapping.strip('"')
            with open(with_mapping, 'r') as fd:
                config = yaml.full_load(fd)
                assert config, "I must have a YAML config."
            logger.debug(f"\t{i}th mapping from `{with_mapping}`")
            mappings.append(config)

    auto_schema = make_autoschema(mappings, existing_schema, raise_errors)

    logger.debug("Save the extended automatic schema in YAML...")
    file_exists = os.path.isfile(extended_schema_filename)
    file_writable = os.access(extended_schema_filename, os.W_OK)

    if file_exists and not file_writable:
        msg = f"Cannot write into file `{extended_schema_filename}`."
        raise exceptions.FileAccessError(msg)

    elif (file_exists and overwrite and file_writable) or (not file_exists):
        with open(extended_schema_filename, 'w') as fd:
            fd.write(yaml.dump(auto_schema))

    elif file_exists and not overwrite:
        msg = f"You asked not to overwrite `{extended_schema_filename}`, but this file exists."
        raise exceptions.FileOverwriteError(msg)

    logger.debug("Done auto schema.")
    return extended_schema_filename


def weave(biocypher_config_path, schema_path, filename_to_mapping, parallel_mapping = 0, reconciliate_sep = "|", affix = "none", type_affix_sep = ":", validate_output = False, sort_key = None, raise_errors = True, progress_bar = False, sub_sample = 100, **kwargs):
    """Calls several mappings, each on the related Pandas-readable tabular data file,
       then reconciliate duplicated nodes and edges (on nodes' IDs, merging properties in lists),
       then export everything with BioCypher.
       Returns the path to the resulting import file.

       Args:
           biocypher_config_path: the BioCypher configuration file.
           schema_path: the assembling schema file.
           filename_to_mapping: a list of 2-tuples mapping data file path to the OntoWeaver mapping yaml file to extract them.
           parallel_mapping (int): Number of workers to use in parallel mapping. Defaults to 0 for sequential processing.
           reconciliate_sep (str): The separator to use for combining values in reconciliation. Defaults to None.
           affix (str): The affix to use for type inclusion. Defaults to "none".
           type_affix_sep: The character(s) separating the label from its type affix. Defaults to ":".
           validate_output: Whether to validate the output of the transformers. Defaults to False.
           raise_errors: Whether to raise errors encountered during the mapping, and stop the mapping process. Defaults to True.
           kwargs: A dictionary of arguments to pass to pandas.read_* functions.

       Returns:
           The path to the import file.
   """
    assert sort_key == None or callable(sort_key)

    logger.info("Extracting data...")
    nodes, edges = extract(filename_to_mapping, parallel_mapping, affix, type_affix_sep, validate_output, raise_errors, progress_bar, sub_sample, **kwargs)

    # The fusion module is independant from OntoWeaver,
    # and thus operates on BioCypher's tuples.
    logger.debug("Convert OntoWeaver elements to BioCypher tuples.")
    bc_nodes = ow2bc(nodes)
    bc_edges = ow2bc(edges)

    logger.info("Fusing data...")
    fnodes, fedges = reconciliate(bc_nodes, bc_edges, reconciliate_sep, raise_errors, progress_bar)

    if sort_key:
        logger.info(f"Sort elements on: {sort_key}.")
        snodes = sorted(fnodes, key = sort_key)
        sedges = sorted(fedges, key = sort_key)
    else:
        logger.debug("Do not sort elements.")
        snodes = fnodes
        sedges = fedges

    bc = biocypher.BioCypher(
        biocypher_config_path = biocypher_config_path,
        schema_config_path = schema_path
    )

    import_file = write(snodes, sedges, bc, raise_errors)

    return import_file


def read_table_file(filename, **kwargs):
    """Read a file with Pandas, using its extension to guess its format.

    If no additional arguments are passed, it will call the
    Pandas `read_*` function with `filter_na = False`, which makes empty cell
    values to be loaded as empty strings instead of NaN values.

    Args:
        filename: The name of the data file the user wants to map.
        kwargs: A dictionary of arguments to pass to pandas.read_* functions.

    Raises:
        exceptions.FeatureError: if the extension is unknown.

    Returns:
        A Pandas DataFrame.
    """

    lpf = loader.LoadPandasFile()
    data = lpf.load([filename], **kwargs)
    return data


def extract_reconciliate_write(biocypher_config_path, schema_path, data_to_mapping, parallel_mapping = 0, reconciliate_sep = "|", affix = "none", type_affix_sep = ":", validate_output = False, sort_key = None, raise_errors = True, **kwargs):
    """Deprecated alias for ``weave`` (since version 1.2).
    """
    logger.warning("The `extract_reconciliate_write` function is deprecated and will be removed in the next version, use `weave` instead.")
    return weave(biocypher_config_path, schema_path, data_to_mapping, parallel_mapping, reconciliate_sep, affix, type_affix_sep, validate_output, sort_key, raise_errors, **kwargs)


def load_extract(datain, with_mapping, with_loader, parallel_mapping = 0, affix="none", type_affix_sep=":", validate_output = False, raise_errors = True, progress_bar = False, sub_sample = 100, **kwargs) -> Tuple[list[Tuple], list[Tuple]]:
    """ Load the given data with the given loader, and apply the given mapping on it.

        Args:
            datain: whatever data item that the with_loader is able to load.
            with_mapping: the mapping filename, string containing "automap", or dict
            with_loader: the loader with which to load datain
            parallel_mapping: if > 0, will run in parallel mode
            affix: whether to add a type affix
            type_affix_sep: a string for separating the ID from the type affix
            validate_output: if True, calls the validate section of the mapping, if any
            raise_errors: if True, stop at the first error, if False, try to proceed anyway
            progress_bar: if True, will show progress bars
            kwargs: arguments passed to the loader function

        Returns:
            a pair of lists, the first one are nodes, the second one are egdes
    """
    logger.debug(f"Use with_loader `{with_loader.__class__.__name__}` to load `{datain}`")

    assert with_loader.allows([datain]), "This loader cannot handle this data"
    nodes = []
    edges = []

    data = with_loader([datain], progress_bar = progress_bar, **kwargs)
    mapping_options = {}

    assert 0.0 < sub_sample and sub_sample <= 100.0, "sub-sample mut be a percentage"
    if sub_sample < 100.0:
        logger.info( f"Sub-sampling {sub_sample}% of {len(data)} rows of input data {datain}.")
        data = data.sample(frac = sub_sample)
    else:
        logger.debug("No sub-sampling.")

    if with_mapping == "automap":
        logger.debug("\twith auto mapping")
        mapper = {}
        mapping_options = {"automap": True}
    else:
        if isinstance(with_mapping, dict):
            logger.debug(f"\twith explicit user mapping: `{with_mapping}`")
            config = with_mapping
        else:
            assert isinstance(with_mapping, str), "I was expecting a file name as value for the data in the data_to_mapping dictionary"
            logger.debug(f"\twith user file mapping: `{with_mapping}`")
            with open(with_mapping, 'r') as fd:
                config = yaml.full_load(fd)

        parser = mapping.YamlParser(
            config,
            validate_output = validate_output,
            raise_errors = raise_errors,
        )
        mapper = parser()

    logger.debug("Instantiate the adapter...")
    adapter = with_loader.adapter(**mapping_options)(
        data,
        *mapper,
        type_affix = affix,
        type_affix_sep = type_affix_sep,
        parallel_mapping = parallel_mapping,
        raise_errors = raise_errors,
        progress_bar = progress_bar,
    )
    logger.info(f"Run {type(adapter).__name__} on {datain}...")
    if parallel_mapping > 0:
        logger.debug(f"\tin parallel over {parallel_mapping} cores")
        adapter.__call__()
        nodes += list(adapter.nodes)
        edges += list(adapter.edges)
    else:
        logger.debug("\tsequentially")
        for ln,le in adapter():
            nodes += ln
            edges += le
    logger.debug("OK — adapter ran.")

    adapter.log_all()
    return nodes, edges


def get_dmk(dmk):
    if len(dmk) == 2:
        data, mapping = dmk
        data_kwargs = {}
    elif len(dmk) == 3:
        data, mapping, data_kwargs = dmk
    else:
        msg = f"The `data_to_mapping` argument must be an iterable of 2- or 3-tuples, I got one item of length {len(dmk)}: `{dmk}`"
        logger.error(msg)
        raise exceptions.CardinalityError(msg)
    return data, mapping, data_kwargs

def pairs(iterable):
    if isinstance(iterable, dict):
        return iterable.items()
    else:
        return iterable


def available_loaders(progress_bar = False):
    lpf = loader.LoadPandasFile(progress_bar)
    lpd = loader.LoadPandasDataframe()
    lrf = loader.LoadOWLFile()
    lrg = loader.LoadOWLGraph()
    ljf = loader.LoadJSONFile()
    ljs = loader.LoadJSONString()
    lsq = loader.LoadSQL()

    return [lpf, lpd, lrf, lrg, ljf, ljs, lsq]


def extract(data_to_mapping, parallel_mapping = 0, affix="none", type_affix_sep=":", validate_output = False, raise_errors = True, progress_bar = False, sub_sample = 100, **kwargs) -> Tuple[list[Tuple], list[Tuple]]:
    """
    Extracts nodes and edges from tabular data files based on provided mappings.

    Args:
        data_to_mapping (list of tuples): a list of 2- or 3-tuples containing data filenames or loded data structure, their corresponding mapping filenames (or a string containing "automap"), and named parameters to load the data (may be an empty dict): ``("data_filename", "mapping_filename", {"parameter":value})``
        parallel_mapping (int): Number of workers to use in parallel mapping. Defaults to 0 for sequential processing.
        affix (str): The affix to use for type inclusion. Defaults to "none".
        type_affix_sep: The character(s) separating the label from its type affix. Defaults to ":".
        validate_output: Whether to validate the output of the transformers. Defaults to False.
        raise_errors: Whether to raise errors encountered during the mapping, and stop the mapping process. Defaults to True.
        progress_bar: if True, will show progress bars
        kwargs: A dictionary of arguments to pass to all loader functions.

    Returns:
        tuple: Two lists of tuples containing nodes and edges.
    """
    assert data_to_mapping

    nodes = []
    edges = []

    loaders = available_loaders(progress_bar)

    for dmk in items_dmk(data_to_mapping):
        data, mapping, data_kwargs = get_dmk(dmk)
        assert isinstance(data_kwargs, dict)

        data_kwargs.update(kwargs) # Merge local args with global args.

        found_loader = False
        for with_loader in loaders:
            logger.debug(f"Trying loader: {type(with_loader).__name__}")
            if with_loader.allows([data]):
                logger.debug("  Loader allows this data type")
                found_loader = True
                try:
                    ln,le = load_extract(data, mapping, with_loader, parallel_mapping, affix, type_affix_sep, validate_output, raise_errors, progress_bar, sub_sample, **data_kwargs)
                except Exception as e:
                    logger.error(f"While loading `{data}` and mapping with `{mapping}`.")
                    raise e
                nodes += ln
                edges += le
                break
            else:
                logger.debug("  Loader does not allow this data type")

        if not found_loader:
            msg = f"I found no loader able to load `{data}`"
            logger.error(msg)
            raise exceptions.FeatureError(msg)

        logger.debug(f"Currently {len(nodes)} nodes and {len(edges)} edges")

    return nodes, edges


def extract_table(df: pd.DataFrame, config: dict, parallel_mapping = 0, affix = "suffix", type_affix_sep = ":", validate_output = False, raise_errors = True):
    """
    Proxy function for extracting from a table all nodes, edges and properties
    that are defined in a PandasAdapter configuration.

    Args:
        df (pd.DataFrame): The DataFrame containing the input data.
        config (dict): The configuration dictionary.
        parallel_mapping (int): Number of workers to use in parallel mapping. Defaults to 0 for sequential processing.
        module: The module in which to insert the types declared by the configuration.
        affix (str): The type affix to use (default is "suffix").
        type_affix_sep (str): The type_affix_sep to use between labels and type annotations (default is ":").
        validate_output: Whether to validate the output of the transformers. Defaults to False.
        raise_errors: Whether to raise errors encountered during the mapping, and stop the mapping process. Defaults to True.

    Returns:
        PandasAdapter: The configured adapter.
    """
    return extract(
        [(df,config)],
        parallel_mapping,
        affix,
        type_affix_sep,
        validate_output,
        raise_errors
    )


def extract_OWL(graph: rdflib.Graph, config: dict, parallel_mapping = 0, affix = "suffix", type_affix_sep = ":", validate_output = False, raise_errors = True):
    """
    Proxy function for extracting from a table all nodes, edges and properties
    that are defined in a PandasAdapter configuration.

    Args:
        graph (rdflib.Graph): The RDF graph containing the input data.
        config (dict): The configuration dictionary.
        parallel_mapping (int): Number of workers to use in parallel mapping. Defaults to 0 for sequential processing.
        module: The module in which to insert the types declared by the configuration.
        affix (str): The type affix to use (default is "suffix").
        type_affix_sep (str): The type_affix_sep to use between labels and type annotations (default is ":").
        validate_output: Whether to validate the output of the transformers. Defaults to False.
        raise_errors: Whether to raise errors encountered during the mapping, and stop the mapping process. Defaults to True.

    Returns:
        OWLAdapter: The configured adapter.
    """
    return extract(
        [(graph,config)],
        parallel_mapping,
        affix,
        type_affix_sep,
        validate_output,
        raise_errors
    )


def reconciliate_write(nodes: list[Tuple], edges: list[Tuple], biocypher_config_path: str, schema_path: str, reconciliate_sep: str = None, raise_errors = True) -> str:
    """
    Reconciliates duplicated nodes and edges, then writes them using BioCypher.

    Args:
        nodes (list): A list of nodes to be reconciliated and written.
        edges (list): A list of edges to be reconciliated and written.
        biocypher_config_path (str): the BioCypher configuration file.
        schema_path (str): the assembling schema file
        reconciliate_sep (str): The separator to use for combining values in reconciliation. Defaults to None.

        FIXME: The raise_errors parameter is currently not used downstream because the fusion classes are to be refactored with error management.
        raise_errors: Whether to raise errors encountered during the mapping, and stop the mapping process. Defaults to True.

    Returns:
        str: The path to the import file.
    """
    fnodes, fedges = reconciliate(nodes, edges, reconciliate_sep, raise_errors)

    import_file = write(fnodes, fedges, biocypher_config_path, schema_path, raise_errors)

    return import_file


def reconciliate(nodes: list[Tuple], edges: list[Tuple], reconciliate_sep: str = "|", raise_errors = True, progress_bar = False) -> Tuple[str]:
    """
    Reconciliates duplicated nodes and edges, then writes them using BioCypher.

    Args:
        nodes (list): A list of nodes to be reconciliated and written.
        edges (list): A list of edges to be reconciliated and written.
        reconciliate_sep (str): The separator to use for combining values in reconciliation. Defaults to None.
        progress_bar: if True, will show progress bars
        raise_errors: Whether to raise errors encountered during the mapping, and stop the mapping process. Defaults to True.

    Returns:
        str: The path to the import file.
    """
    logger.warning(f"`ontoweaver.reconciliate` is deprecated, use `ontoweaver.fusion.fusion` instead.")

    assert all(isinstance(n, tuple) for n in nodes), "I can only reconciliate BioCypher's tuples, maybe you forgot to call `ontoweaver.ow2bc`?"
    assert all(len(n) == 3 for n in nodes), "This does not seem to be BioCypher's tuples"

    assert all(isinstance(e, tuple) for e in edges), "I can only reconciliate BioCypher's tuples, maybe you forgot to call `ontoweaver.ow2bc`?"
    assert all(len(e) == 5 for e in edges), "This does not seem to be BioCypher's tuples"

    logger.info("Fuse duplicated nodes and edges...")
    fnodes, fedges = fusion.fusion(nodes, edges, reconciliate_sep = reconciliate_sep, raise_errors = raise_errors, progress_bar = progress_bar)
    logger.debug(f"OK, {len(fnodes)} nodes and {len(fedges)} edges after fusion")

    return fnodes,fedges


def write(nodes: list[tuple], edges: list[tuple], bc = None, biocypher_config_path: str = None, schema_path: str = None, raise_errors = True) -> str:
    """
    Reconciliates duplicated nodes and edges, then writes them using BioCypher.

    Args:
        nodes (list): A list of nodes to be reconciliated and written.
        edges (list): A list of edges to be reconciliated and written.
        biocypher_config_path (str): the BioCypher configuration file.
        schema_path (str): the assembling schema file
        raise_errors: Whether to raise errors encountered during the mapping, and stop the mapping process. Defaults to True.

    Returns:
        str: The path to the import file.
    """

    if biocypher_config_path and schema_path:
        logger.warning("Passing `biocypher_config_path` and `schema_path` to `ontoweaver.write` is deprecated, pass an instance of BioCypher to `bc` instead.")
        if not bc:
            bc = biocypher.BioCypher(
                biocypher_config_path = biocypher_config_path,
                schema_config_path = schema_path
            )
        else:
            logger.warning("You also passed `bc` to `ontoweaver.write`, I'll ignore both `biocypher_config_path` and `schema_path`.")

    if not nodes and not edges:
        msg = "There is no node or edge to write."
        logger.warning(msg)
        raise RuntimeError(msg)
    else:
        assert all(isinstance(n, tuple) for n in nodes), "I can only write BioCypher's tuples, maybe you forgot to call `ontoweaver.ow2bc`?"
        assert all(len(n) == 3 for n in nodes), "This does not seem to be BioCypher's tuples"

        assert all(isinstance(e, tuple) for e in edges), "I can only write BioCypher's tuples, maybe you forgot to call `ontoweaver.ow2bc`?"
        assert all(len(e) == 5 for e in edges), "This does not seem to be BioCypher's tuples"

        logger.info("Export the graph with BioCypher...")

        assert type(bc) == biocypher.BioCypher, f"{bc}"

        if nodes:
            bc.write_nodes(nodes)
        if edges:
            bc.write_edges(edges)
        #bc.summary()
        import_file = bc.write_import_call()
        logger.info("OK")

        return import_file


def validate_input_data(filename_to_mapping: list, raise_errors = True, **kwargs) -> bool:
    """
    Validates the data files based on provided rules in configuration.

    Args:
        filename_to_mapping (list): a list of 2- or 3-tuples holding data file path, mapping yaml file and data named arguments to pass when loading the data file (optional, may be an empty dict).
        raise_errors: Whether to raise errors encountered during the mapping, and stop the mapping process. Defaults to True.
        kwargs: A dictionary of arguments to pass to all loader functions.

    Returns:
        bool: True if the data is valid, False otherwise.
    """

    assert isinstance(filename_to_mapping, list) # list[ (data_file,mapping_file) ]

    for dmk in filename_to_mapping:
        data_file, mapping_file, data_kwargs = get_dmk(dmk)

        data_kwargs.update(kwargs)

        table = read_table_file(data_file, **data_kwargs)

        with open(mapping_file, 'r') as fd:
            yaml_mapping = yaml.full_load(fd)

        validator = mapping.YamlParser(
            yaml_mapping, types,
            raise_errors=raise_errors
        )._get_input_validation_rules()

        return validate_input_data_loaded(table, validator)


def validate_input_data_loaded(dataframe, validator, raise_errors = True) -> bool:
    """
    Validates the data files based on provided rules in configuration.

    Args:
         dataframe: The loaded pandas DataFrame to validate.
         validator: The mapping object to use for validation.
         raise_errors: Whether to raise errors encountered during the mapping, and stop the mapping process. Defaults to True.

    Returns:
        bool: True if the data is valid, False otherwise.
    """

    # try:
    #     validator(dataframe)
    #     return True
    # except errors.SchemaErrors as exc:
    #     logger.error(f"Validation failed for {exc.failure_cases}.")
    #     return False
    # except Exception as e:
    #     logger.error(f"An unexpected error occurred: {e}")
    #     return False
    validator.make_raise_warnings()
    mgr = errormanager.ErrorManager(raise_errors)

    return validator(dataframe)


def ow2bc(ow_elements):
    """ Convert OntoWeaver objects into BioCypher tuples

        This is useful for converting whatever gets out of OntoWeaver's
        ``weave`` or ``extract*`` functions into tuples that can be
        fed to the fusion module or to BioCypher.
    """
    return [e.as_tuple() for e in ow_elements]

