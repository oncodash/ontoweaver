""" High-level fusion module.
"""
import sys
import yaml
import logging

from typing import Optional
from alive_progress import alive_bar

from . import base
from . import fuse
from . import merge
from . import congregate
from . import serialize
from . import errormanager
from . import exceptions
from . import register

logger = logging.getLogger("ontoweaver")

def register_all(bc = None):
    """Register all known classes of the fusion engine.
    """
    register.for_yaml(serialize.node_id)
    register.for_yaml(serialize.node_id_label)
    register.for_yaml(serialize.node_all)
    register.for_yaml(serialize.node_id_western_name_initials)
    register.for_yaml(serialize.edge_id)
    register.for_yaml(serialize.edge_id_label)
    register.for_yaml(serialize.edge_source_target)
    register.for_yaml(serialize.edge_source_target_label)
    register.for_yaml(serialize.edge_all)
    register.for_yaml(serialize.id)
    register.for_yaml(serialize.id_label)
    register.for_yaml(serialize.all)
    register.for_yaml(serialize.per_type)
    register.for_yaml(serialize.from_transformer)

    register.for_yaml(congregate.serialize_nodes)
    register.for_yaml(congregate.serialize_edges)

    register.for_yaml(pairwise)
    register.for_yaml(first_element)
    register.for_yaml(last_element)

    register.for_yaml(fuse.edge_attributes)
    register.for_yaml(fuse.node_attributes)

    register.for_yaml(merge.error_if_called)
    register.for_yaml(merge.dictry.per_property)
    register.for_yaml(merge.dictry.as_sets)
    register.for_yaml(merge.string.function)
    register.for_yaml(merge.string.use_key)
    register.for_yaml(merge.string.use_first)
    register.for_yaml(merge.string.use_last)
    register.for_yaml(merge.string.ensure_identical)
    register.for_yaml(merge.string.use_longer)
    register.for_yaml(merge.string.use_shorter)
    register.for_yaml(merge.string.ordered_set)
    register.for_yaml(merge.date.earliest)
    register.for_yaml(merge.date.latest)

    if bc:
        register.for_yaml(merge.string.specific_type, ontology = bc._get_ontology())
        register.for_yaml(merge.string.generic_type , ontology = bc._get_ontology())
    else:
        logger.warning(
            "You did not pass a BioCypher instance to the fusion.Engine, " \
            "the following mergers are disabled: " \
            "`merge.string.specific_type`, `merge.string.generic_type`.")


class Engine:

    k_nodes = "nodes"
    k_edges = "edges"
    k_dups = "find_duplicates"
    k_fusion = "fusion"

    def __init__(self, config, bc = None, error_manager = errormanager.default):
        self.error = error_manager
        self.config = config
        self.init_checks()

        register_all(bc)


    def basic_error(self, msg, section = "fusion config"):
        self.error.delay_error(msg, section = section)


    def check_instances(self, subdic, path = []):
        logger.debug(f"{'/'.join(path)}: {subdic}")

        if subdic is None:
            self.basic_error(f"I must have a tag in the `{'/'.join(path)}/` section.")

        if isinstance(subdic, dict):
            for key in subdic:
                if key != "with":
                    # Recursive call.
                    self.check_withs(subdic[key], path + [key])
        # else:
        #     if not isinstance(subdic, yaml.YAMLObject):
        #         self.basic_error(f"I must have a known tag in the `{'/'.join(path)}/` section.")


    def check_basics(self, section):
        assert section in [self.k_nodes, self.k_edges]

        # Check permanent keys.
        if section not in self.config:
            self.basic_error(f"I must have a `{section}` section.")
        else:
            if self.k_dups not in self.config[section]:
                self.basic_error(f"I must have a `{self.k_dups}` key in the `{section}` section.")
            else:
                self.check_instances(self.config[section][self.k_dups], [section, self.k_dups])

            if "fusion" not in self.config[section]:
                self.basic_error(f"I must have a `{self.k_fusion}` key in the `{section}` section.")
            else:
                self.check_instances(self.config[section][self.k_fusion], [section, self.k_fusion])


    def init_checks(self):
        self.check_basics(self.k_nodes)
        self.check_basics(self.k_edges)
        if self.error.log_all():
            self.error("There were errors during the parsing.",
                section = "fusion config",
                exception = exceptions.ParsingDeclarationsError)


    def __call__(self, nodes, edges):

        logger.debug("NODES FUSION...")

        # Instantiate functors managing how to find duplicates.
        # Here, we consider elements to be duplicates if they have the same ID.
        nodes_congregater = self.config[self.k_nodes][self.k_dups]

        # Actually build the dictionary of duplicates.
        for n in nodes_congregater(nodes):
            pass # shows progress bar

        # Instantiate the fusion that will proceeds on pairs of nodes.
        nodes_fusioner = self.config[self.k_nodes][self.k_fusion]

        # fusioned_nodes = set()
        fusioned_nodes = []  # faster than a set
        # Actually run the fusion.
        for n in nodes_fusioner(nodes_congregater):
            # fusioned_nodes.add(n)
            fusioned_nodes.append(n)


        # Fusionners without a fuser (e.g. first_element)
        # cannot possibly keep track edges remapping.
        if hasattr(self.config[self.k_nodes][self.k_fusion], "fuser"):
            logger.debug("EDGES REMAP...")

            # If the fusion merged nodes with different IDs,
            # then the existing edges will have deprecated sources and targets.
            # We need to "remap" them to the new IDs.

            # The fusion kepts track of theses changes (if any)
            # in the following dictionary:
            ID_mapping = self.config[self.k_nodes][self.k_fusion].fuser.ID_mapping

            if len(ID_mapping) > 0:
                # If there is a need to remap.
                remaped_edges = []
                # The remap_edge() function apply the ID_mapping onto the previous edges.
                for e in ontoweaver.fusion.remap_edges(edges, ID_mapping):
                    remaped_edges.append(e)
            else:
                # If we use on_ID/use_key,
                # we shouldn't have any need to remap sources and target IDs in edges.
                remaped_edges = edges
        else:
            remaped_edges = edges

        logger.debug("EDGES FUSION...")
        # Find duplicates
        edges_congregater = self.config[self.k_edges][self.k_dups]

        for e in edges_congregater(remaped_edges):
            pass # progress bar

        edges_fusioner = self.config[self.k_edges][self.k_fusion]

        fusioned_edges = []
        for e in edges_fusioner(edges_congregater):
            fusioned_edges.append(e)

        logger.debug('Convert back elements to BioCypher tuples...')
        # Another way to convert back elements, this is equivalent
        # to the ontoweaver.ow2bc() function that we saw above.
        fnodes = [n.as_tuple() for n in fusioned_nodes]
        fedges = [e.as_tuple() for e in fusioned_edges]

        return fnodes, fedges


class Fusioner:
    """"Interface for classes going over a list of duplicates to decide how to fuse them.

    The contract is to be called on a congregate.Congregater object,
    which holds a `duplicates" member.
    This `Congregater.duplicates` variable is a dictionary mapping
    a key to a list of duplicates.
    The key takes the form of a string made from serializing some members of the targeted elements.

    Derived classes should implement the __call__ method.
    """

    # @abstractmethod
    def __call__(self, congregater: congregate.Congregater) -> set[base.Element]:
        raise NotImplementedError

    def __init__(self, **kwargs): # TODO error_manager = errormanager.default):
        self.error = errormanager.deprecate_raise_errors(**kwargs)

class pairwise(Fusioner):
    """A Fusioner that operates on the duplicates list by reducing it.

    This processes the given Congregater hosting the list of duplicates by
    iterating over each list of duplicates.
    Each merge processes by iterating over them as pairs of candidate ``base.Element``,
    like a classical "reduce" function.

    The given functor called to operate the fusion on a pair of Elements
    should honor the interface of a fuse.Fuser.

    It returns a set of unique (fused) Elements.
    """
    # <TODO update when deprecated>
    def __init__(self,
        fuse: fuse.Fuser,
        progress_bar = False,
        **kwargs
    ):
        super().__init__(**kwargs)
        # </ update when deprecated>
        self.fuser = fuse
        self.progress_bar = progress_bar
        self.nb_fusions = 0


    def step(self, key, elem_list):
        self.fuser.reset()
        assert(elem_list)
        assert(len(elem_list) > 0)

        # Manual functools.reduce without initial state.
        it = iter(elem_list)
        lhs = next(it)
        logger.debug(f"  Fuse {type(lhs).__name__}s with key: `{key}`")
        logger.debug(f"  ├ with itself: {repr(lhs)}")
        self.fuser(key, lhs, lhs)
        self.nb_fusions += 1
        # logger.debug(f"    lhs: {lhs}")
        # logger.debug(f"    fuser.get: {self.fuser.get()}")
        # logger.debug(f"    repr: {repr(self.fuser.get())}")
        logger.debug(f"  │ └ = {repr(self.fuser.get())}")
        for rhs in it:
            logger.debug(f"  ├ with: {repr(rhs)}")
            self.fuser(key, lhs, rhs)
            lhs = self.fuser.get()
            self.nb_fusions += 1
            logger.debug(f"  │ └ = {repr(lhs)}")

        # Convert to final string.
        f = self.fuser.get()
        logger.debug(f"  └ Fused: {repr(f)}")
        assert issubclass(type(f), base.Element), f"{type(f)}"

        return f


    def __call__(self, congregater: congregate.Congregater) -> set[base.Element]:
        if self.progress_bar:
            with alive_bar(len(congregater), file=sys.stderr) as progress:
                for key, elem_list in congregater.duplicates.items():
                    logger.debug(f"Fusion of {type(congregater).__name__} with {type(congregater.serializer).__name__} for key: `{key}`")
                    f = self.step(key, elem_list)
                    yield f
                    progress()
        else:
            for key, elem_list in congregater.duplicates.items():
                logger.debug(f"Fusion of {type(congregater).__name__} with {type(congregater.serializer).__name__} for key: `{key}`")
                f = self.step(key, elem_list)
                yield f

        self.error.delay_info(f"Congregated {len(congregater)} unique {type(congregater).__name__}.")
        self.error.delay_info(f"Performed {self.nb_fusions} fusion operations.")

class Reduce(pairwise):
    def __init__(self, *args, **kwargs):
        logger.warning(f"Class `fusion.Reduce` is deprecated, use `fusion.pairwise` instead")
        super().__init__(*args, **kwargs)


class NthElement(Fusioner):
    """A Fusioner that takes the Nth elemet of the congregated list.

    It returns a set of unique Elements.
    """
    # <TODO update when deprecated>
    def __init__(self,
        nth = 0,
        progress_bar = False,
        **kwargs
    ):
        super().__init__(**kwargs)
        # </ update when deprecated>
        self.progress_bar = progress_bar
        self.nth = nth

    def __call__(self, congregater: congregate.Congregater) -> set[base.Element]:
        if self.progress_bar:
            with alive_bar(len(congregater), file=sys.stderr) as progress:
                for key, elem_list in congregater.duplicates.items():
                    logger.debug(f"Deduplicate {type(congregater).__name__} with {type(congregater.serializer).__name__} for key: `{key}`")
                    f = elem_list[self.nth]
                    yield f
                    progress()
        else:
            for key, elem_list in congregater.duplicates.items():
                logger.debug(f"Deduplicate {type(congregater).__name__} with {type(congregater.serializer).__name__} for key: `{key}`")
                f = elem_list[self.nth]
                yield f


class last_element(NthElement):
    """A Fusioner that takes the last elemet of the congregated list.

    It returns a set of unique Elements.
    """
    # <TODO update when deprecated>
    def __init__(self,
        progress_bar = False,
        **kwargs
    ):
        super().__init__(nth = -1, **kwargs)
        # </ update when deprecated>


class first_element(NthElement):
    """A Fusioner that takes the first elemet of the congregated list.

    It returns a set of unique Elements.
    """
    # <TODO update when deprecated>
    def __init__(self,
        progress_bar = False,
        **kwargs
    ):
        super().__init__(nth = 0, **kwargs)
        # </ update when deprecated>


def remap_edges(edges, ID_mapping):
    """Changes the id_source and id_target of the edges in the given list,
    using the given dictionary, which is usually issued from a fuse.Fuser,
    after it has merged nodes.

    When a fusion occured on nodes, their ID way have changed,
    hence the need to remap the corresponding IDs in edges' sources and targets.

    Args:
        edges: a list of Biocypher tuples representing edges
        ID_mapping: a dictionary mapping old IDs to new Ids

    Returns:
        the list of remaped edges tuples
    """
    nb_remaps = 0
    for et in edges:
        edge = base.GenericEdge.from_tuple(et, serialize.edge.All())
        logger.debug(f"Remap edge: `{edge.as_tuple()}`")

        s = ID_mapping.get(edge.id_source, None)
        if s:
            edge.id_source = s
            nb_remaps += 1

        t = ID_mapping.get(edge.id_target, None)
        if t:
            edge.id_target = t
            nb_remaps += 1

        edge.update_id()

        logger.debug(f"└ to: `{edge.as_tuple()}`")
        yield edge.as_tuple()

    logger.info(f"Remapped {nb_remaps} tips over {len(edges)} edges.")


def reconciliate_nodes(nodes, reconciliate_sep = "|", raise_errors = True, progress_bar = False):
    """Operates a simple fusion on a list of nodes.

    A "reconciliation" finds nodes with duplicated IDs,
    and merge their properties without losing information.
    If nodes with the same IDs have different types,
    a ValueError is raised.

    More precisely:
        - the node Congregater uses serialize.ID,
        - nodes are merged members by members with fuse.Members, which uses:
            - merge.string.UseKey for IDs,
            - merge.string.EnsureIdentical for labels,
            - merge.dictry.Append for properties.

    Args:
        nodes: a list of base.Node

    Returns:
        the list of fused nodes and the ID mapping dictionary
    """
    logger.warning(f"`reconciliate_nodes` is deprecated.")

    assert all(isinstance(n, tuple) for n in nodes), "I can only reconciliate BioCypher's tuples"
    assert all(len(n) == 3 for n in nodes), "This does not seem to be BioCypher's tuples"


    # NODES FUSION
    # Find duplicates
    on_ID = serialize.ID()
    nodes_congregater = congregate.Nodes(on_ID, progress_bar)

    for n in nodes_congregater(nodes):
        pass

    # Fuse them
    use_key    = merge.string.UseKey()
    identicals = merge.string.EnsureIdentical()
    in_lists   = merge.dictry.Append(reconciliate_sep)
    node_fuser = fuse.Members(base.Node,
            merge_ID    = use_key,
            merge_label = identicals,
            merge_prop  = in_lists,
        )

    nodes_fusioner = Reduce(node_fuser, progress_bar)
    fusioned_nodes = set()
    for n in nodes_fusioner(nodes_congregater):
        fusioned_nodes.add(n)

    # logger.debug("Fusioned nodes:")
    # for n in fusioned_nodes:
    #     logger.debug("\t"+repr(n))

    return fusioned_nodes, node_fuser.ID_mapping


def reconciliate_edges(edges, reconciliate_sep = "|", raise_errors = True, progress_bar = False):
    """Operates a simple fusion on a list of edges.

    A "reconciliation" finds edges with duplicated source/target IDs & labels,
    and merge their properties without losing information.

    More precisely:
        - the edge Congregater uses serialize.SourceTargetLabel,
        - edges are merged members by members with fuse.Members, which uses:
            - merge.string.OrderedSet for IDs,
            - merge.string.EnsureIdentical for labels,
            - merge.dictry.Append for properties,
            - merge.string.UseLast for both id_source and id_target.

    Args:
        edges: a list of base.Edge

    Returns:
        the list of fused edges
    """
    logger.warning(f"`reconciliate_nodes` is deprecated.")

    assert all(isinstance(e, tuple) for e in edges), "I can only reconciliate BioCypher's tuples"
    assert all(len(e) == 5 for e in edges), "This does not seem to be BioCypher's tuples"

    # EDGES FUSION
    # Find duplicates
    on_STL = serialize.edge.SourceTargetLabel()
    edges_congregater = congregate.Edges(on_STL, progress_bar)

    for e in edges_congregater(edges):
        pass

    # Fuse them
    set_of_ID       = merge.string.OrderedSet(reconciliate_sep)
    identicals      = merge.string.EnsureIdentical()
    in_lists        = merge.dictry.Append(reconciliate_sep)
    use_last_source = merge.string.UseLast()
    use_last_target = merge.string.UseLast()
    edge_fuser = fuse.Members(base.GenericEdge,
            merge_ID     = set_of_ID,
            merge_label  = identicals,
            merge_prop   = in_lists,
            merge_source = use_last_source,
            merge_target = use_last_target
        )

    edges_fusioner = Reduce(edge_fuser, progress_bar)
    fusioned_edges = set()
    for e in edges_fusioner(edges_congregater):
        fusioned_edges.add(e)

    # logger.debug("Fusioned edges:")
    # for n in fusioned_edges:
    #     logger.debug("\t"+repr(n))

    return fusioned_edges


def reconciliate(nodes, edges, bc = None, reconciliate_sep = "|", raise_errors = True, progress_bar = False):
    """Operates a simple fusion on the given lists of elements.

    A "reconciliation" finds nodes with duplicated IDs
    (within source & target for the related edges),
    and merge their properties without losing information.

    Args:
        nodes: a list of Biocypher's node tuples
        edges: a list of Biocypher's edge tuples

    Returns:
        the list of fused node tuples and the list of fused edge tuples

    See reconciliate_nodes and reconciliate_edges for details.
    """
    logger.warning(f"`ontoweaver.fusion.reconciliate` is deprecated, use `ontoweaver.fusion.fusion` instead.")

    assert all(isinstance(n, tuple) for n in nodes), "I can only reconciliate BioCypher's tuples"
    assert all(len(n) == 3 for n in nodes), "This does not seem to be BioCypher's tuples"

    assert all(isinstance(e, tuple) for e in edges), "I can only reconciliate BioCypher's tuples"
    assert all(len(e) == 5 for e in edges), "This does not seem to be BioCypher's tuples"

    yconfig = f'''
nodes:
    find_duplicates: !serialize_nodes
        key: !node_id
    fusion: !pairwise
        fuse: !node_attributes
            merge_id: !use_key
            merge_label: !ensure_identical
            merge_props: !as_sets
                separator: '{reconciliate_sep}'
edges:
    find_duplicates: !serialize_edges
        key: !edge_source_target_label
    fusion: !pairwise
        fuse: !edge_attributes
            merge_id: !ordered_set
                separator: '{reconciliate_sep}'
            merge_label: !ensure_identical
            merge_props: !as_sets
                separator: '{reconciliate_sep}'
            merge_source: !use_last
            merge_target: !use_last
    '''

    errmgr = errormanager.ErrorManager(raise_errors, progress_bar)
    config = yaml.full_load(yconfig)
    fusion = Engine(config, bc, errmgr)

    return fusion(nodes, edges)


def fusion(nodes: list[tuple], edges: list[tuple], bc = None, reconciliate_sep = "|", raise_errors = True, progress_bar = False, fusion_config = None) -> tuple[str]:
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
    assert all(isinstance(n, tuple) for n in nodes), "I can only reconciliate BioCypher's tuples, maybe you forgot to call `ontoweaver.ow2bc`?"
    assert all(len(n) == 3 for n in nodes), "This does not seem to be BioCypher's tuples"

    assert all(isinstance(e, tuple) for e in edges), "I can only reconciliate BioCypher's tuples, maybe you forgot to call `ontoweaver.ow2bc`?"
    assert all(len(e) == 5 for e in edges), "This does not seem to be BioCypher's tuples"

    assert fusion_config is None or type(fusion_config) == str, "`fusion_config` should be a string here"

    logger.info("Fuse duplicated nodes and edges...")

    if not fusion_config:
        # Default fusion: properties reconciliation.
        fusion_config = f'''
nodes:
    find_duplicates: !serialize_nodes
        key: !node_id
    fusion: !pairwise
        progress_bar: {progress_bar}
        fuse: !node_attributes
            merge_id: !use_key
            merge_label: !ensure_identical
            merge_props: !as_sets
                separator: '{reconciliate_sep}'
edges:
    find_duplicates: !serialize_edges
        key: !edge_source_target_label
    fusion: !pairwise
        progress_bar: {progress_bar}
        fuse: !edge_attributes
            merge_id: !ordered_set
                separator: '{reconciliate_sep}'
            merge_label: !ensure_identical
            merge_props: !as_sets
                separator: '{reconciliate_sep}'
            merge_source: !use_last
            merge_target: !use_last
        '''

    errmgr = errormanager.ErrorManager(raise_errors)
    register_all(bc)
    config = yaml.full_load(fusion_config)
    fusion = Engine(config, bc, errmgr)
    fnodes, fedges = fusion(nodes, edges)

    logger.debug(f"OK, {len(fnodes)} nodes and {len(fedges)} edges after fusion")

    return fnodes,fedges

