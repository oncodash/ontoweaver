Information Fusion
------------------

When integrating several sources of information to create your own SKG,
you will inevitably face a case where two sources provide different
information for the same object. If you process each source with a
separate mapping applied to separate input tables, then each will
provide the same node, albeit with different properties.

This is an issue, as BioCypher does not provide a way to fuse both nodes
in a single one, while keeping all the properties. As of version 0.17, it
will use the last seen node, and discard the first one(s), effectively
loosing information (albeit with a warning). With a raw Biocypher
"adapter", the only way to solve this problem is to implement a single
adapter, which reconciliate the data before producing nodes, which makes
the task difficult and the adapter code even harder to understand.

OntoWeaver simplifies the process by allowing people to focus on source-specific
mappings, and then providing a simple mean to fuse them into a single SKG.
Just like with mapping, OntoWeaver provides a simple declarative configuration
for implementing a fusion.


Reconciliation (default behaviour)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. versionadded:: 1.3

Properties reconciliation is the simplest of fusion problems: one merge nodes,
but one does not want to loose any information stored in properties, even if
they mismatch.

OntoWeaver provides a way to solve the reconciliation problem with its
*high-level information fusion* feature. The fusion features allow to
reconciliate the nodes and edges produced by various *independent*
adapters, by adding a final step on the aggregated list of nodes and
edges.

In some cases, the input data of a single source contains duplicates, or
some properties are scattered across several tables. In such case, the fusion
is also necessary.


Using the ontoweave command
^^^^^^^^^^^^^^^^^^^^^^^^^^^

Since *reconciliation* is the default fusion strategy, you do not have to do anything to enable it, it is active by default when you run at least one
mapping.


Using the library
^^^^^^^^^^^^^^^^^

The generic workflow is to first produce nodes and edges —as usual— then
call the ``fusion`` function on the produced nodes and edges:

.. code-block:: python

   # Call the mappings:
   adapter_A = ontoweaver.tabular.extract_table(input_table_A, mapping_A)
   adapter_B = ontoweaver.tabular.extract_table(input_table_B, mapping_B)

   # Aggregate the nodes and edges:
   nodes = adapter_A.nodes + adapter_B.nodes
   edges = adapter_A.edges + adapter_B.edges

   # Reconciliate:
   fused_nodes, fused_edges = ontoweaver.fusion.fusion(nodes, edges, reconciliate_sep=";")

   # Then you can pass those to biocypher.write_nodes and biocypher.write_edges...

Example of reconciliation
^^^^^^^^^^^^^^^^^^^^^^^^^

OntoWeaver provides the ``fusion`` function, that
implements a sane default reconciliation of nodes. It merges nodes
having the same identifier and the same type, taking care of not losing
any property. When nodes have the same property field showing different
values, it aggregates the values in a list.

This means that if the two following nodes come from two different
sources:

.. code-block:: python

   # From source A:
   ("id_1", "type_A", {"prop_1": "x"}),
   ("id_1", "type_A", {"prop_2": "y"}),

   # From source B:
   ("id_1", "type_A", {"prop_1": "z"})
   ("id_2", "type_A", {"prop_1": "z"})
   ("id_1", "type_b", {"prop_1": "z"})

Then, the result of the reconciliation step above would be:

.. code-block:: python

   # Note how "x" and "z" are separated by reconciliate_sep=";".
   ("id_1", "type_A", {"prop_1": "x;z", "prop_2": "y"})
   ("id_2", "type_A", {"prop_1": "z"})
   ("id_1", "type_B", {"prop_1": "z"})


Introduction to fusion
~~~~~~~~~~~~~~~~~~~~~~

OntoWeaver brings a set of features that also help solving fusion problems
that goes beyond properties reconciliation.

To do so, it is allows to manage two problems:

1. How to detect that two elements are duplicates?
2. How to fuse duplicated element in a single one?

The first problem is handled by constructing a
 dictionary associating a *key* with a list of duplicated elements.
The *key* is a representation of the elements in the form of a string
(a "serialization").
If two elements have the same *key* then they are considered duplicates
and put in the same list, and will be fused together in the second step.

For the second problem, OntoWeaver provides three layers, depending on what one
wants to fuse:

1. a whole *list of duplicated elements*,
2. two duplicated elements,,
3. two member variables (e.g. ID, label, properties, source or target) of two
   duplicated elements.


The simplest approach to fusion is to define how to:

1. decide that two nodes are identical,
2. fuse two identifiers,
3. fuse two type labels, and
4. fuse two properties dictionaries, and then
5. let OntoWeaver browse the nodes by pairs, until everything is fused.


Example of fusion problems
^^^^^^^^^^^^^^^^^^^^^^^^^^

.. note::

    The first section [:ref:`Reconciliation <Reconciliation (default behaviour)>`]
    presented a fusion problem impacting properties.

Now, imagine that you want to merge nodes representing the names of people,
but your data sources use two standards. One uses first names
(e.g. "Dreo, Johann"), but the other uses initials (e.g. "Dreo, J.").
And you would want to fuse those nodes by keeping the identifiers with the most
information.

Since there is missing information in one of the data source, you cannot solve
this with just mapping transformers. You need to solve the corresponding fusion
problem.

OntoWeaver allows to find duplicates on the form with less information
(e.g. using only the last name), but to keep the form with the most information
(e.g. the form with both names) when fusing.

.. note::

    To our knowledge, OntoWeaver is the only SKG processing software allowing
    to solve very generic and complex information fusion problems that way.

    BioCypher (that OntoWeaver uses as a backend) only allows solving
    simplified "deduplication" problems.

    Information fusion features are the ones that allows you to reuse mappings
    tailored for a specific sources, without having to change their
    configuration. You just need to configure the fusion.


Example of a fusion configuration
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Similarly to the mapping configuration, a fusion configuration is a YAML file
that declares the necessary steps, The default *reconciliation* strategy is
declared as:

.. code:: yaml

    nodes:
        find_duplicates: !serialize_nodes  # Serialize nodes to find duplicates.
            key: !node_id  # Only the node ID is used to represent each node.
        fusion: !pairwise  # Fuse nodes two by two, until all duplicates are fused into one node.
            fuse: !node_attributes  # Fuse twwo nodes by merging their attributes.
                merge_id: !use_key  # Use the serialized key as an ID (they should be the same, anyway).
                merge_label: !ensure_identical  # Raise an error if labels (i.e. leaf type) are different.
                merge_props: !as_sets  # Merge each propertes' values in a set of unique values.
                    separator: ';'  # Separated by this character.
    edges:
        find_duplicates: !serialize_edges
            key: !edge_source_target_label  # Edges ID meaning nothing, we consider its nodes IDs and its leaf type.
        fusion: !pairwise
            fuse: !edge_attributes
                merge_id: !ordered_set
                    separator: ';'
                merge_label: !ensure_identical
                merge_props: !as_sets
                    separator: ';'
                merge_source: !use_last  # Use the last encountered source ID (they're all the same anyway).
                merge_target: !use_first # Use the first encountered target ID.


The general form of a fusion configuration is:

.. code:: yaml

    clause: !<operator>  # Note the exclamation point.
        parameter_name: parameter_value

Note that the ``nodes`` and ``edges`` clauses are mandatory, as well as the
``find_duplicates`` and ``fusion`` clauses underneath each of them.
A minimal fusion configuration could look like:

.. code:: yaml

    nodes:
        find_duplicates: !my_serializer  # Your own code, without parameter.
        fusion: !fuse_a_whole_list  # Without parameter.
    nodes:
        find_duplicates: !my_serializer
        fusion: !fuse_a_whole_list

.. hint::

    For advanced users, note that this uses `YAML tags <https://pyyaml.org/wiki/PyYAMLDocumentation#tags>`__
    to implement automatic deserialization of the fusion engine objects.


Find duplicates
~~~~~~~~~~~~~~~

Step 1 is defined attached to the ``find_duplicates`` clause.

OntoWeaver provides "serializers", which allows to extract
the part of a node (or an edge) that should be used when checking equality.

To produce such a *key* from an element, OntoWeaver provides several serializers.
A serializer takes the element as an input, and returns the string key
representing it. For instance, it can return the concatenation of a node's ID
and label, or the concatenation of an edge's source, target and the value of a
specific property.

.. note::

    Finding duplicates by serializing the elements is what allows the algorithm
    to be "fast". Since it stores elements in a dictionary, it has a worst-case
    complexity of *O(n log n)*, but *O(1)* on average.

For example, with 4 nodes all having the same label, using the ``id_label``
serializer, OntoWeaver will detect three duplicated nodes:

::

    ⎡ ┌node1───────┐  ┌node2───────┐  ┌node3───────┐  ┌node4───────┐  ⎤
    ⎢ │   ID: BRCA2┼┐ │   ID: BRCA2┼┐ │   ID: BRCA2┼┐ │   ID: BRCA2┼┐ ⎥
    ⎢ │Label: gene ┼┤ │Label: gene ┼┤ │Label: prot ┼┤ │Label: gene ┼┤ ⎥
    ⎢ │Props:      ││,│Props:      ││,│Props:      ││,│Props:      ││ ⎥
    ⎢ │⎧ source: A⎫││ │⎧ source: B⎫││ │⎧ source: B⎫││ │⎧ source: B⎫││ ⎥
    ⎢ │⎨version: 1⎬││ │⎨version: 2⎬││ │⎨version: 2⎬││ │⎨version: 3⎬││ ⎥
    ⎢ │⎩  level: I⎭││ │⎩  level: I⎭││ │⎩  level:II⎭││ │⎩  level: I⎭││ ⎥
    ⎣ └────────────┘│ └────────────┘│ └────────────┘│ └────────────┘│ ⎦
                    │               │               │               │
                    │       !serialize_nodes        │               │
                    │           key: !node_id_label │               │
                    │               │               │               │
                    ▼               ▼               ▼               ▼
       keys = ["BRCA2gene"  ,  "BRCA2gene"  ,  "BRCA2prot"  ,  "BRCA2gene"]
      └───┬────────────────────────────────────────────────────────────────┘
          │                          
          │ find_duplicates     
          │                          
          ▼                          
    ⎧             ⎡ ┌node1───────┐ ┌node2───────┐ ┌node4───────┐ ⎤ ⎫
    ⎪             ⎢ │   ID: BRCA2│ │   ID: BRCA2│ │   ID: BRCA2│ ⎥ ⎪
    ⎪             ⎢ │Label: gene │ │Label: gene │ │Label: gene │ ⎥ ⎪
    ⎪"BRCA2gene": ⎢ │Props:      │,│Props:      │,│Props:      │ ⎥ ⎪
    ⎪             ⎢ │⎧ source: A⎫│ │⎧ source: B⎫│ │⎧ source: B⎫│ ⎥ ⎪
    ⎪             ⎢ │⎨version: 1⎬│ │⎨version: 2⎬│ │⎨version: 3⎬│ ⎥ ⎪
    ⎪             ⎢ │⎩  level: I⎭│ │⎩  level: I⎭│ │⎩  level: I⎭│ ⎥ ⎪
    ⎪             ⎣ └────────────┘ └────────────┘ └────────────┘ ⎦ ⎪
    ⎨ ,                                                            ⎬
    ⎪             ⎡ ┌node3───────┐ ⎤                               ⎪
    ⎪             ⎢ │   ID: BRCA2│ ⎥                               ⎪
    ⎪             ⎢ │Label: prot │ ⎥                               ⎪
    ⎪"BRCA2prot": ⎢ │Props:      │ ⎥                               ⎪
    ⎪             ⎢ │⎧ source: B⎫│ ⎥                               ⎪
    ⎪             ⎢ │⎨version: 2⎬│ ⎥                               ⎪
    ⎪             ⎢ │⎩  level:II⎭│ ⎥                               ⎪
    ⎩             ⎣ └────────────┘ ⎦                               ⎭

A node being composed of an identifier, a type label, and a properties
dictionary, serializers
reflect the useful combinations of those components.

.. note::

    The serializers do not transform the actual ID of the element.
    They compute a key that is used as an identifier, only during the search
    for duplicates.

    That way, you may use serializers that remove some information,
    to find a common denominator between nodes,
    but then keep the element ID that provides the *most* information when
    fusing nodes.

.. hint::

    Advanced user can instantiate those function objects, and pass them to the
    ``congregate`` module, to find which nodes are duplicates of each other.
    For example:

    .. code-block:: python

       on_ID = serialize.id() # Instantiation.
       congregater = congregate.serialize_nodes(on_ID) # Instantiation.
       congregater(my_nodes) # Actual processing call.
       # congregater now holds a dictionary of duplicated nodes.

.. versionchanged:: 2.0.0

    All serializers were renamed from CamelCase to snake_case.


Basic node serializers
^^^^^^^^^^^^^^^^^^^^^^

- ``node_id`` (only the identifier),
- ``node_id_label`` (the identifier and the type label),
- ``node_all`` (the identifier, the type label, and the properties).


Basic edges serializers
^^^^^^^^^^^^^^^^^^^^^^^

- ``edge_id``,
- ``edge_id_label``,
- ``edge_source_target`` (identifiers of the source and the target nodes),
- ``edge_source_target_label`` (nodes identifiers and the edge leaf type),
- ``edge_all``.


node_id_western_name_initials
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

.. versionadded:: 1.10.0

This serializer takes the canonical form of a western name
(e.g. "Dreo, Johann") and transform it in a form with only the initials of the
first name (e.g. "Dreo, J."), for use as the serialized key.

Example of use:

.. code:: yaml

    find_duplicates: !serialize_nodes
        key: !node_id_western_name_initials

.. note::

    Serialized keys are only seen by the ``find_duplicate`` operator.
    What is actually used as a fused ID is managed by mergers
    (see the next :ref:`Fusion of duplicates` section).


per_type
^^^^^^^^

.. versionadded:: 1.10.0

This serializer allows to apply different serializers on different element
types.

It takes a dictionary mapping the type label to an instance of a serializer.
The special key ``"*"`` applies to all types not having a specific
serializer.

.. code:: yaml

    find_duplicates: !per_type
        default_key: '*'
        types:
            person: !node_id_western_name_initials
            '*': !node_id_label

.. note::

    Serialized keys are only seen by the ``find_duplicates`` operator.
    What is actually used as a fused ID is managed by mergers
    (see the next :ref:`Fusion of duplicates` section).

In our example, if you configure the fusion to use the ``use_longer`` merger,
then only the long name form will be used as an ID, even if the duplicate
search was done on the short name.

.. versionchanged:: 2.0.0
    The first argument is renamed from "type_to_serializer" to "types".
    The parameter ``default_key`` can be used to change the default ``"*"``
    to anything else.

.. hint::

    Advanced users can use the equivalent code:

    .. code:: python

        on_short_name = ontoweaver.serialize.per_type({
            "person": ontoweaver.serialize.node.id_western_name_initials(),
            "*": ontoweaver.serialize.node_id(),
        })
        nodes_congregater = ontoweaver.congregate.Nodes(on_short_name)


from_transformer
^^^^^^^^^^^^^^^^

.. versionadded:: 1.10.0

.. versionchanged:: 2.0.0

    Accepts a string for its ``transformer_t`` parameter.

This serializer allows to apply a mapping transformer
(see section :ref:`Common Mapping`) for making a serialized key.


To use it, you need to pass the transformer class, followed by the
list of fields on which to apply the transformation, and then the parameters of
the transformer.

For example, using the :ref:`replace` transformer:

.. code:: yaml

    !from_transformer
        transformer_t: replace  # No exclamation point!
        fields: id  # Could be a list.
        forbidden: '\.'
        substitute: ''
    '''

This will serialize any element's ID (e.g. "Ph.D.") in a key that contains no
dot (e.g. "PhD").

.. note::

    Serialized keys are only seen by ``find_duplicates``.
    What is actually used as a fused ID is managed by mergers
    (see the next :ref:`Fusion of duplicates` section).

In our example, if you configure the fusion to use the ``use_longer`` merger,
then only the long diploma form ("Ph.D.") will be used as an ID, even if the
duplicate search was done on the short version.

Available fields are:

- ``id``,
- ``label``,
- ``id_source``,
- ``id_target``,
- ``properties``.


.. hint::

    Advanced users can instantiate the object by passing directly a transformer
    class:

    .. code:: python

        without_dots = ontoweaver.serialize.per_type({
            "diploma": ontoweaver.serialize.from_transformer(
                ontoweaver.transformer.replace,
                    fields = ["id"],  # id, label, properties, id_source or id_target
                    forbidden = r'\.',
                    substitute = '',
            ),
            "*": ontoweaver.serialize.node_id(),
        })
        nodes_congregater = ontoweaver.congregate.Nodes(without_dots)


Fusion of duplicates
~~~~~~~~~~~~~~~~~~~~

Pairwise fusion
^^^^^^^^^^^^^^^

Once the element duplicates are sorted out, each list of duplicates must be
reduced to a single item. To do so, OntoWeaver provides a ``pairwise`` reduction
algorithm, that merge elements two by two.

This allow parallel algorithms as well as an easy definition of how to merge two
elements. The only constraint is that the fusion of two elements should be
indenpendent of what's inside the other elements.

For example, the three duplicated nodes shown in the previous section would be
merged into a single node in two steps:

::

    duplicates:
    ⎧             ⎡ ┌node1───────┐ ┌node2───────┐ ┌node4───────┐ ⎤ ⎫
    ⎪             ⎢ │   ID: BRCA2│ │   ID: BRCA2│ │   ID: BRCA2│ ⎥ ⎪
    ⎪             ⎢ │Label: gene │ │Label: gene │ │Label: gene │ ⎥ ⎪
    ⎨"BRCA2gene": ⎢ │Props:      │,│Props:      │,│Props:      │ ⎥ ⎬
    ⎪             ⎢ │⎧ source: A⎫│ │⎧ source: B⎫│ │⎧ source: B⎫│ ⎥ ⎪
    ⎪             ⎢ │⎨version: 1⎬│ │⎨version: 2⎬│ │⎨version: 3⎬│ ⎥ ⎪
    ⎪             ⎢ │⎩  level: I⎭│ │⎩  level: I⎭│ │⎩  level: I⎭│ ⎥ ⎪
    ⎩             ⎣ └────────────┘ └────────────┘ └────────────┘ ⎦ ⎭
                           ▲              ▲              │
                           │              └──────────────┘
                           │              FIRST pairwise step:
                           │              merge node2 and node3 into node2.
                           │              │
                           └──────────────┘
                         SECOND pairwise step:
                         merge node1 and node2,
                         one now have a single node.

To fuse two elements, OntoWeaver's main strategy is to fuse each of their
attributes separately. This again allows for a *very* simple strategy definition,
since attributes are either strings (IDs or label) or dictionaries (properties).

Each ``pairwise`` step would consists in calling mergers on each attribute pairs,
for example, for the second step (of the diagram above):

::

    ⎛            ┌node1───────┐ ┌node2─────────┐ ⎞                      ┌node────────────┐
    ⎜            │   ID: BRCA2│ │   ID: BRCA2  │ ⎟ ──────use_first─────▶│   ID: BRCA2    │
    ⎜┌key──────┐ │Label: gene │ │Label: gene   │ ⎟ ──ensure_identicals─▶│Label: gene     │
    ⎜│BRCA2gene│,│Props:      │,│Props:        │ ⎟ ───────as_sets──────▶│Props:          │
    ⎜└─────────┘ │⎧ source: A⎫│ │⎧ source: B  ⎫│ ⎟   ┄┄┄┄{A}+{B}┄┄┄┄┄▷  │⎧ source: A,B  ⎫│
    ⎜            │⎨version: 1⎬│ │⎨version: 2,3⎬│ ⎟   ┄┄┄┄{1}+{2,3}┄┄┄▷  │⎨version: 1,2,3⎬│
    ⎜            │⎩  level: I⎭│ │⎩  level: I  ⎭│ ⎟   ┄┄┄┄{I}+{I}┄┄┄┄┄▷  │⎩  level: I    ⎭│
    ⎝            └────────────┘ └──────────────┘ ⎠                      └────────────────┘

To use this fusion strategy, the configuration is:

.. code:: yaml

    nodes:
        find_duplicates: !serialize_nodes
            key: !node_id
        fusion: !pairwise  # Reduce the duplicates list by merging nodes two by two.
            fuse: !node_attributes  # Merge two nodes by merging their attributes separately.
                merge_id: !use_first
                merge_label: !ensure_identical
                merge_props: !as_sets


OntoWeaver provides several "mergers", for merging two nodes’ components into
a single one.


.. hint::

    Advanced users can use the corresponding code:

    .. code-block:: python

           # How to merge two components:
           use_first  = merge.string.use_first() # Instantiation.
           identicals = merge.string.ensure_identical()
           in_lists   = merge.dictry.append(reconciliate_sep)

           # Assemble those function objects in an object that knows
           # how to apply them member by member:
           fuser = fuse.Nodes(
                   merge_ID    = use_first,  # How to merge two identifiers.
                   merge_label = identicals, # How to merge two type labels.
                   merge_prop  = in_lists,   # How to merge two properties dictionaries.
               )

           # Apply a "reduce" step (browsing pairs of nodes, until exhaustion):
           fusioner = pairwise(fuser) # Instantiation.
           fusioned_nodes = fusioner(congregater) # Call on the previously found duplicates.


Basic string mergers
^^^^^^^^^^^^^^^^^^^^

Mergers can be used for attributes that are strings:

- the element identifier (passed onto the ``merge_id`` parameter of
  ``fuse: !<nodes/edges>_attributes``),
- edges' source and target identifiers (``merge_source`` and ``merge_target``),
- label (leaf type of the element, ``merge_label``),

Basic mergers are:

- ``use_key``: replace the identifier with the serialization key used at the
  ``find_duplicates`` step,
- ``use_first``/``use_last``: replace the type label with the first/last
  one seen,
- ``use_longer`` (or ``use_shorter``): use the longer (or the shorter) string
  seen (added in version 1.10.0).
- ``ensure_identical``: if two nodes’ components are not equal, raise an
  error,
- ``ordered_sets``: aggregate all the components of all the seen nodes
  into a single, lexicographically ordered list (joined by a
  user-defined ``separator``).

For example:

.. code:: yaml

    edges:
        find_duplicates: !serialize_edges
            key: !edge_source_target_label
        fusion: !pairwise
            fuse: !edge_attributes
                merge_id: !ordered_set
                    separator: ";"
                merge_label: !ensure_identical
                merge_source: !use_first
                merge_target: !use_last
                merge_props: !as_sets  # See section "Basic dictionary mergers"


Types mergers
^^^^^^^^^^^^^

Two string mergers allow to merge the *labels* of two elements (when using 
``merge_label``), based on whether they are higher or lower in the type
hierarchy of the taxonomy of the ontology:

- ``specific_type``: selects the type that brings a *more precise* information.
  It sets the value to the most generic common *subtype*
  (among the two given elements) *in the taxonomy hierarchy*.
- ``generic_type``: selects the type that brings a *more generic* information.
  sets the value to the most specific common *supertype*
  (among the two given elements) *in the taxonomy hierarchy*.

The ``specific_type`` and ``generic_type`` mergers may be tricky to grasp.
The diagram below is an example, showing two fusions of two pairs of nodes,
coming from different sources. The nodes have different labels,
from the same taxonomy tree.

::
 
       Taxonomy                Graph nodes     Fusion operators  Merged labels
    ┌──────┴────────┐        ┌──────┴───────┐   ┌──────┴─────┐   ┌─────┴────┐
      root
      └ feature
        └ alteration ┄┄label┄ (Node {src:1}) ⎫
          ├ mutation                         ⎬┄┄ specific_type ┄┄⏵ SNP
          │ └ SNP ┄┄┄┄┄label┄ (Node {src:2}) ⎭⎫
          │                                   ⎬┄ generic_type ┄┄┄⏵ alteration
          └ CNV ┄┄┄┄┄┄┄label┄ (Node {src:3})  ⎭
            └ CNA

Note how, in this example, ``generic_type`` can output a type label that's
neither of the type labels of the input nodes, but the common supertype,
higher in the hierarchy.

.. note:: 

    If the two merged elements have *incompatible* types, both mergers will
    raise an error.

.. hint::

    Advanced users using the library should note that those mergers are registered
    for use through a YAML configuration by the ``fusion.Engine`` only when
    the BioCypher's ontology is passed to it. 


``function`` string merger
^^^^^^^^^^^^^^^^^^^^^^^^^^

 this is a generic merger that you instantiate by passing a
  function that takes two argument and returns a result. This way, you can use
  any existing binary function (i.e. that takes two argument and returns a
  single result) as a merger. Optionally, it can be instanciated with an additional
  unary function (i.e. that takes one argument and returns a single result), that
  is applied before the binary function, on both arguments of the merger call.


Basic dictionary mergers
^^^^^^^^^^^^^^^^^^^^^^^^

Those mergers can be used on the properties dictionary
(with the ``merge_propos`` parameter).

Basic dictionary mergers:

- ``as_sets``: merge all seen dictionaries in a single one, and aggregate
  all the unique values of all the duplicated fields into a single
  string (joined by a user-defined separator). The items in the string are not
  sorted.

  This merger operates on the whole dictionary of the properties.
  If you want to apply atomic string mergers to each property, separately,
  so that each property value pair is merged differently, see
  :ref:`per_property`.

  .. note::

    The default separator is set to ``separator = "|"``.

    .. versionchanged:: 1.10.4

        If the separator is set to ``None`` or an empty string, the ``as_sets``
        merger will not join a string, but let the list of values pass as a Python list.
        This may lead to undefined behavior (depending on your fusion engine)
        but may also be useful if you have some very specific fusion problems.


.. _per_property:

Merging properties with ``per_property``
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

.. versionadded:: 1.8.0

.. versionchanged:: 1.10.4
    Allows to pass a default merger.

``per_property`` merges properties one by one, each with a different merger.
This is somehow a "meta-merger", that encapsulates string mergers and apply
them on the dictionary of properties. To be instantiated, it needs a
dictionary mapping the name of each properties toward an instance of a
StringMerger.

For example:

.. code:: yaml

    nodes:
        find_duplicates: !serialize_nodes
            key: !node_all
        fusion: !pairwise
            fuse: !node_attributes
                merge_id: !use_first
                merge_label: !ordered_set
                merge_props: !per_property  # <-- per_property
                    default_key: '*'  # Change the default key, applied to all non-listed property names..
                    properties:
                        source: !ordered_set  # "source" property.
                            separator: ';'  # Parameter for `ordered_set`.
                        ref: !use_last  # "ref" property.
                        '*': !ordered_set  # Default merging strategy.
                            separator: ';'

The default merger is indicated by the key ``"*"``, this default key can be
changed with the parameter ``default_key``, as shown above.

The following diagram explains what ``per_property`` does:

::

      ⎛            ┌node1───────┐ ┌node2─────────┐ ⎞                         ┌node────────────┐
      ⎜            │   ID: BRCA2│ │   ID: BRCA2  │ ⎟ ────────use_first──────▶│   ID: BRCA2    │
      ⎜┌key──────┐ │Label: gene │ │Label: gene   │ ⎟ ───ensure_identicals───▶│Label: gene     │
      ⎜│BRCA2gene│,│Props:      │,│Props:        │ ⎟ ──────per_property─────▶│Props:          │
      ⎜└─────────┘ │⎧ source: A⎫│ │⎧ source: B  ⎫│ ⎟   ┄┄┄┄ordered_set┄┄┄┄▷  │⎧ source: A,B  ⎫│
      ⎜            │⎨version: 1⎬│ │⎨version: 3  ⎬│ ⎟   ┄┄┄┄┄use_first┄┄┄┄┄▷  │⎨version: 1    ⎬│
      ⎜            │⎩  level: I⎭│ │⎩  level: II ⎭│ ⎟   ┄┄┄┄┄use_last┄┄┄┄┄┄▷  │⎩  level: II   ⎭│
      ⎝            └────────────┘ └──────────────┘ ⎠                         └────────────────┘

.. hint::

    Advanced users can use the following code:

    .. code:: python

        props_merger = merge.dictry.per_property({
            "source": merge.string.OrderedSet(),
            "version": merge.string.UseFirst(),
            "level": merge.string.UseLast(),
            "*": merge.string.OrderedSet(),  # Default for unspecified properties.
        })

        # You can then pass it as a property merger:
        node_fuser = fuse.Members(base.Node,
            merge_ID    = whatever,
            merge_label = something,
            merge_prop  = props_merger  # <-- here.
        )

    To change the default key, pass an explicit dictionary:

    .. code:: python

        props_merger = merge.dictry.per_property(
            default_key = "default",
            {
                "default": merge.string.OrderedSet(),
            }
        )


Merging with any binary functions
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

.. versionadded:: 1.8.0

.. warning::

    This merger is not available in YAML fusion configuration.
    To use it, you need to instantiate your fusion engine with library code.

The ``string.function`` merger allows to use any Python function to perform the
merge between two string values.

That is, any function taking two strings and returning a single one can be used
as a merger.

For instance, in order to apply Python's ``max`` function, you would do:

.. code::

    my_max = ontoweaver.merge.string.function(max)
    # And pass my_max to the fusion engine.

    # This equivalent to instantiating the following class:
    class MyMax(ontoweaver.merge.string.StringMerger):
        def merge(self, key, lhs, rhs):
            self.set( max(lhs, rhs) )

.. note::

    As of now, OntoWeaver operates on property values that are always strings.

.. note:: 
    
    Calling Python's ``max`` function on two strings will return the farthests
    in alphabetical order.

If you need to convert the property values to something else before calling the
binary function, ``function`` allows a second parameter that is a unary function,
that will be called before the binary one.

That way, to select the max of the two property values interpreted as integers,
you would do:

.. code::

    my_max = ontoweaver.merge.string.function(max, int)

    # This equivalent to instantiating the following class:
    class MyMax(ontoweaver.merge.string.StringMerger):
        def merge(self, key, lhs, rhs):
            self.set( max( int(lhs), int(rhs) ) )

A merger instantiated with ``function`` can be used just as any other merger.
For instance, in order to generate the following example:

::

      ⎛            ┌node1───────┐ ┌node2─────────┐ ⎞                         ┌node────────────┐
      ⎜            │   ID: BRCA2│ │   ID: BRCA2  │ ⎟ ────────use_first──────▶│   ID: BRCA2    │
      ⎜┌key──────┐ │Label: gene │ │Label: gene   │ ⎟ ───ensure_identicals───▶│Label: gene     │
      ⎜│BRCA2gene│,│Props:      │,│Props:        │ ⎟ ──────per_property─────▶│Props:          │
      ⎜└─────────┘ │⎧ source: A⎫│ │⎧ source: B  ⎫│ ⎟   ┄┄┄┄ordered_set┄┄┄┄▷  │⎧ source: A,B  ⎫│
      ⎜            │⎨version: 1⎬│ │⎨version: 3  ⎬│ ⎟   ┄function(max,int)┄▷  │⎨version: 3    ⎬│
      ⎜            │⎩  level: I⎭│ │⎩  level: II ⎭│ ⎟   ┄┄┄function(max)┄┄┄▷  │⎩  level: II   ⎭│
      ⎝            └────────────┘ └──────────────┘ ⎠                         └────────────────┘

You would need to define a merger for the properties as follow:

.. code:: python

    props_merger = per_property({
        "source": OrderedSet(),
        "version": function(max, int),
        "level": function(max)
    })



Advanced fusion management
~~~~~~~~~~~~~~~~~~~~~~~~~~


Advanced YAML for fusion
^^^^^^^^^^^^^^^^^^^^^^^^

As recalled in section :ref:`advanced_yaml_mapping`, YAML allows the use of
anchors and aliases to avoid repetition in your configuration file.

Note that this allows capturing whole sections, which can be handy with
``per_property`` or ``per_type`` if you have many common values:

.. code:: yaml

    nodes:
        find_duplicates: !serialize_nodes
            key: !node_all
        fusion: !pairwise
            fuse: !node_attributes
                merge_id: !use_first
                merge_label: !ordered_set
                merge_props: !per_property
                    default_key: '%'
                    properties: &common_pmergers  # <-- Anchor all the parameters below.
                        escat: !ordered_set
                        ref: !ordered_set
                            separator: &common_sep ';'  # <-- Anchor a single parameter value.
                        '%': !ordered_set
                            separator: *common_sep  # <-- Insert the value.
    edges:
        find_duplicates: !serialize_edges
            key: !edge_source_target_label
        fusion: !pairwise
            fuse: !edge_attributes
                merge_id: !ordered_set
                    separator: *common_sep  # <-- Aliases can point to anywhere else.
                merge_label: !ensure_identical
                merge_props: !per_property
                    default_key: '%'
                    properties:
                        <<: *common_pmergers  # <-- Insert the captured parameters section.
                merge_source: !use_first
                merge_target: !use_last


Remaping edges
^^^^^^^^^^^^^^

.. hint::

    This step is largely compatible for any classical fusion configuration.
    It is called by default after any node fusion provided with OntoWeaver.

    You only need to call it if you code your own fusion engine.

Once this fusion step is done, is it possible that the edges that were
defined by the initial adapters refer to node IDs that do not exist
anymore. Fortunately, the fuser keeps track of which ID was replaced by
which one. And this can be used to remap the edges’ *target* and
*source* identifiers:

.. code-block:: python

   remaped_edges = remap_edges(edges, fuser.ID_mapping)

Finally, the same fusion step can be done on the resulting edges (some
of which are now duplicates, because they were remapped):

.. code-block:: python

       # Find duplicates:
       on_STL = serialize.edge.SourceTargetLabel()
       edges_congregater = congregate.Edges(on_STL)
       edges_congregater(edges)

       # How to fuse them:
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

       # Fuse them:
       edges_fusioner = Reduce(edge_fuser)
       fusioned_edges = edges_fusioner(edges_congregater)

Because all those steps are performed onto OntoWeaver’s internal
classes, they need to be converted back to Biocypher’s tuples:

.. code-block:: python

       return [n.as_tuple() for n in fusioned_nodes], [e.as_tuple() for e in fusioned_edges]


Low-level Library Interfaces
^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Each of the steps mentioned in the previous section involves a functor
class that implements a step of the fusion process. Users may provide
their own implementation of those interfaces, and make them interact
with the others.

The first function interface is the ``congregate.Congregater``, whose
role is to consume a list of Biocypher tuples, find duplicated elements,
and store them in a dictionary mapping a key to a list of elements.

This allows to implementation of a de-duplication algorithm with a time
complexity in O(n·log n).

A ``Congregater`` is instantiated with a ``serialize.Serializer``,
indicating which part of an element is to be considered when checking
for equality.

The highest level fusion interface is ``fusion.Fusioner``, whose role is
to process a ``congregate.Congregater`` and return a set of fusioned
nodes.

OntoWeaver provides ``fusion.Reduce`` as an implementation of
``Fusioner``, which itself relies on an interface whose role is to fuse
two elements: ``fuse.Fuser``.

OntoWeaver provides a ``fuse.Members`` as an implementation, which
itself relies on ``merge.Merger``, which role is to fuse two elements’
*components*.

So, from the lower to the higher level, the following three interfaces
can be implemented:

1. ``merge.Merger`` —(used by)→ ``fuse.Members`` —(used by)→
   ``fusion.Reduce``
2. ``fuse.Fuser`` —(used by)→ ``fusion.Reduce``
3. ``fusion.Fusioner``

For instance, if you need a different way to *merge* elements
*components*, you should implement your own ``merge.Merger`` and use it
when instantiating ``fuse.Members``.

If you need a different way to *fuse* two *elements* (for instance for
deciding their type based on their properties), implement a
``fuse.Fuser`` and use it when instantiating a ``fusion.Reduce``.

If you need to decide how to fuse whole *sets* of duplicated nodes (for
instance if you need to know all duplicated nodes before deciding which
type to set), implement a ``fusion.Fusioner`` directly.
