""" The module holding utility functions for the main command line interface.
"""

import os
import re
import sys
import yaml
import json
import inspect
import logging
import natsort
import pathlib
import platform
import networkx
import argparse
import importlib
import subprocess
import jsonargparse
import xdg_base_dirs as xdg

import biocypher

import ontoweaver

def config_logger(name):
    logger = logging.getLogger(name)

    logger.propagate = False

    # Clear existing handlers (optional, avoids duplicates)
    logger.handlers.clear()

    # Create a console handler
    console_handler = logging.StreamHandler()

    # Define and set formatter with clean timestamp
    formatter = logging.Formatter(
        style = '{',
        fmt = "{levelname:>7s} ⎹ {message}",
        # datefmt="%Y-%m-%d %H:%M:%S"
    )
    console_handler.setFormatter(formatter)

    # Add handler to logger
    logger.addHandler(console_handler)

    return logger

logger = config_logger("ontoweaver")

# The file read by --config-input, if it is not set by the user.
DEFAULT_CONFIG_INPUT = "ontoweave-config-input.yaml"

# Additional error codes not handled by ontoweaver.exceptions.* classes.
error_codes = {
    "NetworkXError"   : 129,
    "Exception"       : 255,
}

def call_with_error_handling(func, *args, **kwargs):
    """Call the given function with the given argument,
    while system-exiting with the appropriate message and error code.
    """
    if "debug" in kwargs:
        debug = kwargs.pop("debug")

    if "section" in kwargs:
        sec = kwargs.pop("section")
        section = f" during {sec}"
    else:
        section = ""

    if debug:
        # In debug mode, let the exception ends the process and display the stack.
        return func(*args, **kwargs)
    else:
        # In non-debug mode, just display error messages and exit with error code.
        try:
            return func(*args, **kwargs)
        except ontoweaver.exceptions.OntoWeaverError as e:
            etype = type(e).__name__
            logger.error(f"{etype}{section} (in `ontoweave.{func.__name__}`)")
            edoc = type(e).__doc__
            if edoc:
                logger.error(edoc)
            logger.error(e)
            sys.exit(type(e).code)
        except networkx.exception.NetworkXError as e:
            logger.error(f"{type(e).__name__}{section} (in `ontoweave.{func.__name__}`).")
            logger.error(e)
            # probably "type not in the digraph"
            logger.error("Double check that you use the rdfs:label for this type in your schema, and not the IRI anchor, or look for any typo.")
            sys.exit(error_codes["NetworkXError"])
        except Exception as e:
            logger.error(f"UNKNOWN ERROR{section} (in `ontoweave.{func.__name__}`).")
            logger.error(e)
            sys.exit(error_codes["Exception"])


def check_file(filename):
    """Exit if the given filename does not exists or is not readable."""
    if not os.path.isfile(filename):
        logger.error(f"File `{filename}` not found.")
        # FIXME raise without exit if asked.debug
        sys.exit(ontoweaver.exceptions.FileError.code)

    if not os.access(filename, os.R_OK):
        logger.error(f"Cannot access file `{filename}`.")
        # FIXME raise without exit if asked.debug
        sys.exit(ontoweaver.exceptions.FileAccessError)


def load_config_input(filename):
    """Read the parameters used to load the input data files from a YAML file.

    The file holds a list of data filenames, each with its parameters:

        - data.csv:
            decimal: ","
            dtype:
                A: string

    Return a dictionary of the form {"filename": {"parameter": value}}.
    An absent file is an error, except for the default one.
    """
    if filename == DEFAULT_CONFIG_INPUT and not os.path.exists(filename):
        return {}

    check_file(filename)
    with open(filename) as fd:
        try:
            entries = yaml.safe_load(fd)
        except yaml.YAMLError as e:
            logger.error(f"YAML parsing error: {e}, while parsing: `{filename}`")
            sys.exit(ontoweaver.exceptions.ParsingError.code)

    config = {}
    for entry in entries or []:
        if not isinstance(entries, list) or not isinstance(entry, dict) \
            or not all(isinstance(kwargs, (dict, type(None))) for kwargs in entry.values()):
            logger.error(f"Cannot use `{filename}`, it should be a list of" \
                          " `- DATA:` items, each holding `parameter: value` pairs.")
            sys.exit(ontoweaver.exceptions.ConfigError.code)

        for data_file, kwargs in entry.items():
            config.setdefault(data_file, {}).update(kwargs or {})

    return config


def config_directories(appname = "ontoweave"):
    """Yield standard configuration directories (as defined by XDG under MocOS/Unix)."""
    myos = platform.system()
    logger.debug(f"Detected OS: {os}")

    #NOTE: All matched config files will be parsed and applied in the given order.
    if myos == "Windows":
        if "APPDATA" in os.environ:
            yield pathlib.Path(os.environ["APPDATA"])
        yield pathlib.Path("~")/pathlib.Path("AppData")/pathlib.Path("Roaming")/pathlib.Path(appname)

    elif myos == "Java" or myos == "":
        logger.warning(f"I don't know where to search for configuration files on platform `{myos}`, I'll only search in current directory")

    else: # Probably an Unix flavor (Darwin, Linux, Solaris, IRIX, etc.)
        # XDG will return the default defined in the specification
        # if the env variables are not set, so hardcoded defaults
        # like "~/.config/" should not be necessary.
        for p in xdg.xdg_config_dirs():
            yield p/appname
        yield xdg.xdg_config_home()/appname

    yield pathlib.Path("../src/ontoweaver")


def config_paths(appname = "ontoweave"):
    """Yield any path named <appname>.yaml in standard configuration directories."""
    dirs = config_directories()
    for p in dirs:
        yield str(p / (appname+".yaml"))


def make_cli_parser(appname, config_files):
    """Create a CLI parser.

    appname: the name of the CLI
    config_files: a list of config files, more probably from calling config_paths()
    """

    do = jsonargparse.ArgumentParser(
        description = "A command line tool to run OntoWeaver mapping adapters on a set of tabular data, and call the created BioCypher export scripts.",
        epilog = f"Example usage:\n  {appname} table.csv:mapping.yaml\n  {appname} --biocypher-config config.yaml --auto-schema xschema.yaml table1.csv:mapping1.yaml table2.tsv:mapping1.yaml table3-part*.parquet:mapping2.yaml --import-script-run",
        default_config_files = config_files,
        env_prefix="ONTOWEAVE",
        default_env = True, # By default jsonargparse does not check environment, so one enables it explicitly.
        formatter_class = argparse.RawTextHelpFormatter,
        logger = logger, # FIXME jsonargparse seems to override any later config of logging, this seems like a bug.
    )

    do.add_argument("mapping", metavar="DATA:MAPPING", nargs="+",
        help=f"Run the given YAML MAPPING to extract data from the tabular DATA (usually a CSV). Several mappings can be passed to {appname}. You may also use the same mapping on different data files. If set to `STDIN`, will read the list of mappings from standard input.")

    do.add_argument("-c", "--config", metavar="FILE", action=jsonargparse.ActionConfigFile,
        help=f"The {appname} configuration file, which can host the same arguments than the command line tool. [default: {' or '.join(config_files)}]")

    do.add_argument("-f", "--fusion", metavar="FILE", default="RECONCILIATION",
        help=f"The fusion strategy YAML configuration file. [default: %(default)s (properties reconciliation)]")

    do.add_argument("-C", "--biocypher-config", metavar="FILE", default="biocypher_config.yaml",
        help="The BioCypher config file (the one managing ontologies and the output backend). [default: %(default)s]")

    do.add_argument("-s", "--biocypher-schema", metavar="FILE", default="schema.yaml",
        help="The BioCypher schema file (the one managing node and edge types). [default: %(default)s]")

    do.add_argument("-m", "--auto-schema", metavar="FILE", default=None,
        help="Automatically generate a BioCypher schema from the mapping(s)," \
             " and save it into FILE." \
             " If an existing schema is passed with --biocypher-schema," \
             " then it is extended and saved into FILE." \
             " Raises an error if FILE already exists," \
             " unless --auto-schema-overwrite is passed. [default: %(default)s]")

    do.add_argument("-W", "--auto-schema-overwrite", action="store_true",
        help="Overwrite the schema generated with --auto-schema" \
             " if it exists [default: do not overwrite the auto schema]")

    do.add_argument("-P", "--progress-bars", action="store_true",
        help="Show progress bars on potentially heavy processings" \
        " (NOTE: using --log-level=DEBUG will mess up the display of progress bars).")

    do.add_argument("-p", "--parallel", metavar="NB_CORES", default="0",
        help=f"Number of processor cores to use when processing with multi-threading." \
         " `0` means a sequential processing (no parallelization, the default)." \
        f" Use 'auto' to let {appname} do its best to use a good number." \
         " NOTE: disables --progress-bars. [default: %(default)s]")

    do.add_argument("-i", "--import-script-run", action="store_true",
        help=f"If passed {appname} will call the import scripts created by Biocypher for you.")

    do.add_argument("-R", "--sort", metavar="KEY", default = "none",
        choices = ["none", "ascend"],
        help="Sort nodes and edges on their IDs. [default: %(default)s]")

    do.add_argument("-r", "--register", metavar="PYTHON_MODULE", nargs="*", default=[],
        help="Register all transformers available in the given module.")

    do.add_argument("-S", "--prop-sep", metavar="CHARACTER", default = ";",
        help="The character used to separate property values fused in the same property at the reconciliation step. [default: %(default)s]")

    do.add_argument("-a", "--type-affix", choices=["suffix","prefix","none"], default="none",
        help="Where to add the type string to the ID label. [default: %(default)s]")

    do.add_argument("-A", "--type-affix-sep", metavar="CHARACTER", default=":",
        help="Character used to separate the label from the type affix. [default: %(default)s]")

    do.add_argument("-E", "--pass-errors", action="store_true",
        help="When an error occurs, log is, and then try to continue processing. If not passed, the default behavior is to raise errors immediatly and stop execution.")

    do.add_argument("-u", "--sub-sample", type=float, default=100.0,
        help="Reduce the size of input data by random sampling of the given percentage of items" \
        "(e.g. lines, for tabular data). '100' means no sub-sampling. [default: %(default)s]")

    do.add_argument("-l", "--log-level", default="WARNING",
        choices=['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'],
        help="Configure the log level. [default: %(default)s]")

    do.add_argument("-v", "--validate-only", action="store_true",
                    help="Only validate the given input data, do not apply the mapping.")

    do.add_argument("-V", "--validate-output", action="store_true",
                    help="Validate the output data against the mapping rules.")

    do.add_argument("-e", "--pandas-sep", metavar="CHARACTER",
        help="Character used by the Pandas module to separate values in the input file database. [default: guessed from the extension]")

    do.add_argument("--config-input", metavar="FILE", default=DEFAULT_CONFIG_INPUT,
        help="A YAML file listing the parameters used to load the input data files," \
        " instead of passing them as JSON in the DATA:MAPPING argument." \
        " Parameters passed as JSON take precedence over this file. [default: %(default)s, if it exists]")

    do.add_argument("-D", "--debug", action="store_true",
        help="Run in debug mode. Disables `--pass-errors`. NOTE: this will disable explicit error codes and show the call stack.")
        # Implies `--log-level DEBUG`.

    return do


def parse_data_map(data_map, config_input = {}):
    """
    Parse a data-to-mapping argument of the form DATA[{"key":val}]:MAPPING.

    config_input: additional parameters for each DATA, as returned by load_config_input().
                  The ones passed as JSON take precedence.
    """
    if ":" not in data_map:
        msg = f"Cannot parse the DATA[{{KWARGS}}]:MAPPING `{data_map}`, I cannot find the colon character."
        logger.error(msg)
        sys.exit(ontoweaver.exceptions.ConfigError.code)

    # Last token is always the mapping file.
    tokens = data_map.split(":")
    map = tokens[-1]

    # All other okens may be JSON stuff.
    data_args = ":".join(tokens[:-1])
    m = re.fullmatch(r'^([^{}]+)(\{.*\})$', data_args.strip())
    if m:
        data = m.group(1)
        json_args = m.group(2)
        try:
            kwargs = json.loads(json_args)
        except json.decoder.JSONDecodeError as e:
            logger.error(f"JSON parsing error: {e}, while parsing: `{json_args}`")
            sys.exit(ontoweaver.exceptions.ParsingError.code)
    else:
        # No JSON kwargs.
        data = data_args
        kwargs = {}

    kwargs = {**config_input.get(data, {}), **kwargs}

    logger.debug(f"        - data file: `{data}`, load with kwargs: {kwargs}, process by mapping file: `{map}`")
    return data,map,kwargs


def extract(asked):

    if asked.debug:
        # if asked.log_level != "DEBUG":
        #     logger.setLevel("DEBUG")
        #     logger.warning(f"You asked for --debug but set --log-level={asked.log_level}, I will ignore that and set --log-level=DEBUG")
        if asked.pass_errors:
            logger.warning("You asked for --debug but passed --pass-errors, I will ignore that.")
        # asked.log_level = "DEBUG"
        asked.pass_errors = False

    logger.setLevel(asked.log_level)

    if not sys.stderr.isatty():
        logger.warning("You asked for --progress-bars," \
        " but the standard error output is not in a virtual terminal." \
        " This would prevent their correct display. I'll disable them.")
        asked.progress_bars = False

    logger.debug("OntoWeave parameters:")

    logger.debug(f"    fusion: `{asked.fusion}`")
    logger.debug(f"    config: `{asked.biocypher_config}`")
    logger.debug(f"    schema: `{asked.biocypher_schema}`")
    logger.debug(f"    auto-schema: `{asked.auto_schema}`")
    logger.debug(f"    progress-bars: `{asked.progress_bars}`")
    logger.debug(f"    prop-sep: `{asked.prop_sep}`")
    logger.debug(f"    type-affix: `{asked.type_affix}`")
    logger.debug(f"    type-affix-sep: `{asked.type_affix_sep}`")
    logger.debug(f"    pandas-sep: `{asked.pandas_sep}`")
    logger.debug(f"    import-script-run: `{asked.import_script_run}`")
    logger.debug(f"    sort: `{asked.sort}`")
    logger.debug(f"    register: `{asked.register}`")
    logger.debug(f"    debug: `{asked.debug}`")
    logger.debug(f"    log-level: `{asked.log_level}`")
    logger.debug(f"    pass-errors: `{asked.pass_errors}`")
    logger.debug(f"    config-input: `{asked.config_input}`")
    logger.debug(f"    validate-only: `{asked.validate_only}`")
    logger.debug(f"    validate-output: `{asked.validate_output}`")

    logger.debug(f"    asked mappings: `{asked.mapping}`")
    asked_mapping = []

    if asked.mapping == ["STDIN"]:
        while True:
            try:
                item = sys.stdin.readline()
            except UnicodeDecodeError:
                continue
            except KeyboardInterrupt:
                break
            if not item:
                break
            asked_mapping.append(item)
    else:
        asked_mapping = asked.mapping

    config_input = load_config_input(asked.config_input)

    logger.debug("    parsed mappings:")
    file_mappings = []
    for data_map in asked_mapping:
        data_file,map_file,kwargs = parse_data_map(data_map, config_input)
        file_mappings.append((data_file, map_file, kwargs))
        logger.debug(f"    `{data_file}`{kwargs} => `{map_file}`")

        # Check data and mappings files.
        if '*' not in data_file and '?' not in data_file:
            # Do not check if we are globbing several data_file files.
            check_file(data_file)

        if map_file != "automap":
            check_file(map_file)

    if asked.parallel == "auto":
        parallel = min(32, (os.process_cpu_count() or 1) + 4)
    else:
        parallel = int(asked.parallel)
    logger.debug(f"    parallel: `{asked.parallel}`")

    # Late import to avoid useless Biocypher's logs when asking for --help.
    from biocypher._logger import get_logger as biocypher_logger

    config_logger("biocypher")
    # biocypher_logger("biocypher").setLevel(asked.log_level)
    biocypher_logger("biocypher").setLevel("WARNING")

    # Validate the input data if asked.
    if asked.validate_only:
        logger.info("Validating input data frame...")
        call_with_error_handling(
            # function
            ontoweaver.validate_input_data,
            # its arguments
            filename_to_mapping = file_mappings,
            sep = asked.pandas_sep,
            raise_errors = not asked.pass_errors,
            # Error handling parameters
            debug = asked.debug,
            section = "validation of input data"
        )

    # Register all transformers existing in the given modules.
    ontoweaver.transformer.register_all( asked.register )

    # Double check file inputs and exit on according errors.
    check_file(asked.biocypher_config)

    # --auto-schema will generate this file instead of reading it.
    if not asked.auto_schema:
        check_file(asked.biocypher_schema)
    else:
        try:
            with open(asked.biocypher_schema) as fd:
                existing_schema = yaml.safe_load(fd)
        except Exception as e:
            logger.debug(e)
            msg = "There is no valid existing BioCypher schema," \
                  " I will create a completely new one."
            logger.info(msg)
            existing_schema = {}
        else:
            logger.info(f"Loaded the existing schema `{asked.biocypher_schema}`," \
                         " I will now extend it.")

        logger.info("Validating input data frame...")
        extended_schema_filename = call_with_error_handling(
            # function
            ontoweaver.autoschema,
            # its arguments
            file_mappings,
            existing_schema,
            asked.auto_schema,
            asked.auto_schema_overwrite,
            not asked.pass_errors,
            # Error handling parameters
            debug = asked.debug,
            section = "validation of input data"
        )

        # Replace the schema filename with the autoschema one.
        logger.debug(f"Extend the original schema `{asked.biocypher_schema}` into `{extended_schema_filename}`")
        asked.biocypher_schema = extended_schema_filename

    if asked.validate_output:
        validate_output = True
    else:
        validate_output = False

    kw = {}
    if asked.pandas_sep:
        kw = {"sep": asked.pandas_sep}

    logger.info(f"Extracting the graph...")
    nodes,edges = call_with_error_handling(
        # function
        ontoweaver.extract,
        # arguments
        file_mappings,
        parallel_mapping = parallel,
        affix = asked.type_affix,
        type_affix_sep = asked.type_affix_sep,
        validate_output = validate_output,
        raise_errors = not asked.pass_errors,
        progress_bar = asked.progress_bars,
        sub_sample = asked.sub_sample,
        **kw,
        # Error handling parameters
        debug = asked.debug,
        section = "extracting"
    )

    # The fusion module is independant from OntoWeaver,
    # and thus operates on BioCypher's tuples.
    logger.debug("Convert OntoWeaver elements to BioCypher tuples.")
    bc_nodes = ontoweaver.ow2bc(nodes)
    bc_edges = ontoweaver.ow2bc(edges)

    return bc_nodes,bc_edges


def reconciliate(bc_nodes, bc_edges, asked):
    logger.warning("`ontoweave.reconciliate` is deprecated, use `ontoweave.fusion` instead.")


def fusion(bc_nodes, bc_edges, bc, asked):

    fusion_config = None
    if asked.fusion and asked.fusion != "RECONCILIATION":
        check_file(asked.fusion)
        try:
            with open(asked.fusion, 'r') as fd:
                fusion_config = fd.read()
        except Exception as e:
            logger.error(e)
            logger.error(f"I cannot read the YAML fusion config file `{asked.fusion}`")
            raise e

    logger.info("Fusing data...")
    fnodes, fedges = call_with_error_handling(
        # function
        ontoweaver.fusion.fusion,
        # its arguments
        bc_nodes,
        bc_edges,
        bc = bc,
        reconciliate_sep = asked.prop_sep,
        raise_errors = not asked.pass_errors,
        progress_bar = asked.progress_bars,
        fusion_config = fusion_config,
        # Error handling parameters
        debug = asked.debug,
        section = "fusion"
    )

    return fnodes,fedges


def write(fnodes, fedges, bc, asked):

    if asked.sort == "none":
        sort_key = None
    elif asked.sort == "ascend":
        sort_key = natsort.natsort_keygen()
    else:
        msg = f"Unsupported sorting type `{asked.sort}`"
        logger.error(msg)
        sys.exit("ConfigError")

    assert sort_key == None or callable(sort_key)
    if sort_key:
        logger.info(f"Sort elements on: {sort_key}.")
        snodes = sorted(fnodes, key = sort_key)
        sedges = sorted(fedges, key = sort_key)
    else:
        logger.debug("Do not sort elements.")
        snodes = fnodes
        sedges = fedges

    import_file = call_with_error_handling(
        # function
        ontoweaver.write,
        # arguments
        snodes,
        sedges,
        bc = bc,
        raise_errors = not asked.pass_errors,
        # Error handling parameters
        debug = asked.debug,
        section = "writing"
    )

    check_file(import_file)

    if asked.import_script_run:
        shell = os.environ["SHELL"]
        logger.info(f"Run import scripts with {shell}...")
        if asked.debug:
            subprocess.run([shell, import_file])

        else:
            try:
                subprocess.run([shell, import_file])
            except Exception as e:
                logger.error(e)
                sys.exit(ontoweaver.exceptions.SubprocessError.code)

    return import_file


def make_biocypher(asked):
        return biocypher.BioCypher(
            biocypher_config_path = asked.biocypher_config,
            schema_config_path = asked.biocypher_schema
        )
