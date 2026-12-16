import yaml
import inspect
import logging
import ontoweaver

logger = logging.getLogger("ontoweaver")

ontoweaver.fusion.register_all()

def test_yaml_tags_init_constructors_auto():
    logger.debug(f"\n########## {inspect.stack()[0][3]} ##########")

    class Shout:
        def __init__(self, title = None):
            # logger.debug(f"Instantiate: Shout/{type(self).__name__}")
            self.title = title
            self.caster = 0

    class Beast:
        def __init__(self, name, shout):
            # logger.debug(f"Instantiate: Beast/{type(self).__name__}")
            self.shout = shout
            self.casted = 0

    ontoweaver.register.for_yaml(Shout)
    ontoweaver.register.for_yaml(Beast)

    y = yaml.full_load("""
tests:
    - !Beast
        name: shouter
        shout: !Shout
            title: "Grrrr" # Explicit value
    - !Beast
        name: calm
        shout: !Shout
            {} # Explicit empty dict
    - !Beast
        name: calm
        shout: !Shout # Empty scalar
    - !Beast
        name: calm
        shout: !Shout "" # Explicit empty scalar
    - !Beast
        name: Discreet
        shout: !Shout
            - "Miaow" # Explicit list
    - !Beast
        name: Discreet
        shout: !Shout
            [] # Explicit empty list
    """)
    for m in y["tests"]:
        # logger.debug(m)
        # logger.debug(dir(m))
        # logger.debug(m.shout)
        # logger.debug(dir(m.shout))
        assert hasattr(m, "casted")
        assert hasattr(m.shout, "caster")


    try:
        y = yaml.full_load("""
        tests:
            - !Beast
                name: Discreet
                shout: !Shout
                    bob: uncle # Unknown param
            """)
    except TypeError as e:
        pass


def test_manual_instantiation():
    logger.debug(f"\n########## {inspect.stack()[0][3]} ##########")

    node_id = ontoweaver.serialize.node_id()
    cong = ontoweaver.congregate.serialize_nodes(node_id)
    # logger.debug(dir(cong))
    assert hasattr(cong, "progress_bar")


def test_fusion_config_congregate():
    logger.debug(f"\n########## {inspect.stack()[0][3]} ##########")

    yconfig = '''
nodes:
    find_duplicates: !serialize_nodes
        key: !node_id
    '''

    config = yaml.full_load(yconfig)
    logger.debug(config)

    cong = config["nodes"]["find_duplicates"]
    assert hasattr(cong, "progress_bar")


def test_fusion_config_error_if_called():
    logger.debug(f"\n########## {inspect.stack()[0][3]} ##########")

    yconfig = '''
--- !error_if_called
    '''

    obj = yaml.full_load(yconfig)
    logger.debug(obj)

    got_err = False
    try:
        obj(1,2,3)
    except ontoweaver.exceptions.FusionError as e:
        got_err = True

    assert got_err


def test_fusion_config_as_set():
    logger.debug(f"\n########## {inspect.stack()[0][3]} ##########")

    yconfig = '''
--- !as_sets {}
    '''

    obj = yaml.full_load(yconfig)
    logger.debug(obj.separator)

    assert obj.separator == "|"

    yconfig = '''
--- !as_sets
    separator: '%'
    '''

    obj = yaml.full_load(yconfig)
    logger.debug(obj.separator)

    assert obj.separator == "%"


def test_yaml_submap():
    logger.debug(f"\n########## {inspect.stack()[0][3]} ##########")

    class CLS:
        def __init__(self, submap = None):
            if submap:
                self.submap = submap
            else:
                self.submap = {}

    ontoweaver.register.for_yaml(CLS)

    yconfig = '''
obj: !CLS
    submap:
        a: A
        b: B
    '''

    d = yaml.full_load(yconfig)
    logger.debug(d)
    assert "obj" in d
    assert isinstance(d["obj"], CLS)
    assert "a" in d["obj"].submap
    assert d["obj"].submap["a"] == "A"


def test_fusion_config_per_property():
    logger.debug(f"\n########## {inspect.stack()[0][3]} ##########")

    yconfig = '''
--- !per_property
    default_key: '%'
    properties:
        escat: !ordered_set
        ref: !ordered_set
            separator: ';'
        '%': !ordered_set
            separator: ';'
    '''

    pp = yaml.full_load(yconfig)
    logger.debug(pp)
    assert pp.pmergers, f"{pp.pmergers}"


def test_fusion_config_reconciliate():
    logger.debug(f"\n########## {inspect.stack()[0][3]} ##########")

    yconfig = '''
nodes:
    find_duplicates: !serialize_nodes
        key: !node_id
    fusion: !pairwise
        fuse: !node_attributes
            merge_id: !use_key
            merge_label: !ensure_identical
            merge_props: !per_property
                default_key: '%'
                properties:
                    escat: !ordered_set
                    ref: !ordered_set
                        separator: ';'
                    '%': !ordered_set
                        separator: ';'
edges:
    find_duplicates: !serialize_edges
        key: !edge_source_target_label
    fusion: !pairwise
        fuse: !edge_attributes
            merge_id: !ordered_set
                separator: ';'
            merge_label: !ensure_identical
            merge_props: !as_sets
                separator: ';'
            merge_source: !use_last
            merge_target: !use_last
    '''

    config = yaml.full_load(yconfig)
    logger.debug(config)
    assert config["nodes"]["fusion"].fuser.merged.prop.pmergers, f'{config["nodes"]["fusion"].fuser.merged.prop.pmergers}'
    assert config["edges"]["fusion"].fuser.merged.prop.separator, f'{config["edges"]["fusion"].fuser.merged.prop.separator}'
    fusion = ontoweaver.fusion.Engine(config)

    nodes = []
    edges = []

    # Convert OntoWeaver elements to BioCypher tuples.
    bc_nodes, bc_edges = ontoweaver.ow2bc(nodes), ontoweaver.ow2bc(edges)

    # If you want to add nodes and edges from a BioCypher "raw" adapter,
    # now is the time.

    cong = config["nodes"]["find_duplicates"]
    assert hasattr(cong, "progress_bar")

    fnodes, fedges = fusion(bc_nodes, bc_edges)


def test_fusion_config_aliases():
    logger.debug(f"\n########## {inspect.stack()[0][3]} ##########")

    yconfig = '''
nodes:
    find_duplicates: !serialize_nodes
        key: !node_all
    fusion: !pairwise
        fuse: !node_attributes
            merge_id: !use_first
            merge_label: !ordered_set
            merge_props: !per_property
                default_key: '%'
                properties: &common_pmergers
                    escat: !ordered_set
                    ref: !ordered_set 
                        separator: &common_sep ';'
                    '%': !ordered_set
                        separator: *common_sep
edges:
    find_duplicates: !serialize_edges
        key: !edge_source_target_label
    fusion: !pairwise
        fuse: !edge_attributes
            merge_id: !ordered_set
                separator: *common_sep
            merge_label: !ensure_identical
            merge_props: !per_property
                default_key: '%'
                properties:
                    <<: *common_pmergers
            merge_source: !use_first
            merge_target: !use_last
    '''

    config = yaml.full_load(yconfig)
    logger.debug(config)
    node_pmergers = config["nodes"]["fusion"].fuser.merged.prop.pmergers
    edge_pmergers = config["edges"]["fusion"].fuser.merged.prop.pmergers
    assert node_pmergers, f'{node_pmergers}'
    assert edge_pmergers, f'{edge_pmergers}'
    assert node_pmergers == edge_pmergers
    fusion = ontoweaver.fusion.Engine(config)

    nodes = []
    edges = []

    # Convert OntoWeaver elements to BioCypher tuples.
    bc_nodes, bc_edges = ontoweaver.ow2bc(nodes), ontoweaver.ow2bc(edges)

    # If you want to add nodes and edges from a BioCypher "raw" adapter,
    # now is the time.

    cong = config["nodes"]["find_duplicates"]
    assert hasattr(cong, "progress_bar")

    fnodes, fedges = fusion(bc_nodes, bc_edges)


def test_fusion_config_deduplicate():
    logger.debug(f"\n########## {inspect.stack()[0][3]} ##########")

    yconfig = '''
nodes:
    find_duplicates: !serialize_nodes
        key: !node_id
    fusion: !last_element
edges:
    find_duplicates: !serialize_edges
        key: !edge_source_target_label
    fusion: !first_element
    '''

    config = yaml.full_load(yconfig)
    logger.debug(config)
    fusion = ontoweaver.fusion.Engine(config)

    bc_nodes = [
        ('1', 'n', {'A': 'a'}),
        ('2', 'n', {'B': 'b'}),
        ('2', 'n', {'A': 'a'}),
        ('1', 'n', {'B': 'b'}),
    ]
    bc_edges = [
        ('_', '1', '2', 'e', {'C': 'c'}),
        ('_', '1', '2', 'e', {'D': 'd'})
    ]

    fnodes, fedges = fusion(bc_nodes, bc_edges)

    assert len(fnodes) == 2
    assert len(fedges) == 1
    assert ('1', 'n', {'A': 'a'},) not in fnodes
    assert ('2', 'n', {'B': 'b'},) not in fnodes
    assert ('_', '1', '2', 'e', {'D': 'd'},) not in fedges

# FIXME TODO test merge.function"
# FIXME TODO test merge.specific/generic_type"

