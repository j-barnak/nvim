# Differs

## GenericGraph

### `class qbindiff.GenericGraph` [source](https://diffing.quarkslab.com/_modules/qbindiff/abstract.html#GenericGraph)

Bases: [`object`](https://docs.python.org/3/library/functions.html#object)

Abstract class representing a generic graph

#### `abstract property edges: Iterable[tuple[NodeLabel, NodeLabel]]`

Iterate over the edges. An edge is a pair (node_label_a, node_label_b)

**Returns:** An `Iterable` over the edges.

#### `abstract get_node(node_label: NodeLabel) → GenericNode` [source](https://diffing.quarkslab.com/_modules/qbindiff/abstract.html#GenericGraph.get_node)

Get the node identified by the *node_label*

**Parameters:** **node_label** – the unique identifier of the node

**Returns:** The node identified by the label

#### `abstract items() → Iterable[tuple[NodeLabel, GenericNode]]` [source](https://diffing.quarkslab.com/_modules/qbindiff/abstract.html#GenericGraph.items)

Iterate over the items. Each item is {node_label: node}

**Returns:** A `Iterable` over the items. Each item is a tuple (node_label, node)

#### `abstract property node_labels: Iterable[NodeLabel]`

Iterate over the node labels

**Returns:** An `Iterable` over the node labels

#### `abstract property nodes: Iterable[GenericNode]`

Iterate over the nodes themselves

**Returns:** An `Iterable` over the nodes

## GenericNode

### `class qbindiff.GenericNode` [source](https://diffing.quarkslab.com/_modules/qbindiff/abstract.html#GenericNode)

Bases: [`Hashable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Hashable)

Abstract class representing a generic node

#### `abstract get_label() → NodeLabel` [source](https://diffing.quarkslab.com/_modules/qbindiff/abstract.html#GenericNode.get_label)

Get the label associated to this node

**Returns:** The node label associated with this node
