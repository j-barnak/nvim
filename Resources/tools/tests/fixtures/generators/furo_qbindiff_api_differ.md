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

## QBinDiff

### `class qbindiff.QBinDiff(primary: Program, secondary: Program, distance: Distance = Distance.haussmann, normalize: bool = False, **kwargs)` [source](https://diffing.quarkslab.com/_modules/qbindiff/differ.html#QBinDiff)

Bases: [`Differ`](#qbindiff.Differ)

QBinDiff class that provides a high-level interface to trigger a diff between two binaries.

**Parameters:**

- **primary** – The primary binary of type `qbindiff.loader.Program`
- **secondary** – The secondary binary of type `qbindiff.loader.Program`
- **distance** – the distance function used when comparing the feature vector extracted from the graphs.
- **normalize** – Normalize the two programs Call Graphs with a series of heuristics. Look at [`normalize()`](#qbindiff.QBinDiff.normalize) for more information.

#### `DTYPE`

alias of `float32`

#### `export_to_bindiff(filename: str) → None` [source](https://diffing.quarkslab.com/_modules/qbindiff/differ.html#QBinDiff.export_to_bindiff)

Exports diffing results inside the BinDiff format

**Parameters:** **filename** – Name of the output diffing file

#### `get_similarities(primary_idx: list[int], secondary_idx: list[int]) → ArrayLike1D` [source](https://diffing.quarkslab.com/_modules/qbindiff/differ.html#QBinDiff.get_similarities)

Returns the similarity scores between the nodes specified as parameter. Uses MinHash fuzzy hash at basic block level to give a similarity score.

**Parameters:**

- **primary_idx** – List of node indexes inside the primary
- **secondary_idx** – List of node indexes inside the secondary

**Returns:** A sequence with the corresponding similarities of the given nodes

#### `match_import_functions(sim_matrix: SimMatrix, primary: Program, secondary: Program, primary_mapping: dict[Addr, Idx], secondary_mapping: dict[Addr, Idx]) → None` [source](https://diffing.quarkslab.com/_modules/qbindiff/differ.html#QBinDiff.match_import_functions)

Anchoring phase. This phase considers import functions as anchors to the matching and set these functions similarity to 1. This anchoring phase is necessary to obtain a good match.

**Parameters:**

- **sim_matrix** – The similarity matrix of between the primary and secondary, of type `qbindiff.types:SimMatrix`
- **primary** – The primary binary of type `qbindiff.loader.Program`
- **secondary** – The secondary binary of type `qbindiff.loader.Program`
- **primary_mapping** – Mapping between the primary function addresses and their corresponding index
- **secondary_mapping** – Mapping between the secondary function addresses and their corresponding index

#### `normalize(program: Program) → Program` [source](https://diffing.quarkslab.com/_modules/qbindiff/differ.html#QBinDiff.normalize)

Normalize the input Program. In some cases, this can create an exception, caused by a thunk function.

**Parameters:** **program** – the program of type `qbindiff.loader.Program` to normalize.

**Returns:** the normalized program

#### `register_feature_extractor(extractor_class: type[FeatureExtractor], weight: float | None = 1.0, distance: Distance | None = None, **extra_args) → None` [source](https://diffing.quarkslab.com/_modules/qbindiff/differ.html#QBinDiff.register_feature_extractor)

Register a feature extractor class. This will include the corresponding feature in the similarity matrix computation

**Parameters:**

- **extractor_class** – A feature extractor of type `qbindiff.features.extractor`
- **weight** – Weight associated to the corresponding feature. Default is 1.
- **distance** – Distance used only for this feature. It does not make sense to use it with bnb feature, but it can be useful for the WeisfeilerLehman feature.

#### `register_postpass(pass_func: GenericPostPass, **extra_args) → None` [source](https://diffing.quarkslab.com/_modules/qbindiff/differ.html#QBinDiff.register_postpass)

Register a new post-pass that will operate on the similarity matrix. The passes will be called in the same order as they are registered and each one of them will operate on the output of the previous one.

**Parameters:** **pass_func** – Pass method to apply on the similarity matrix. Example: a Pass that enforces the matches considering certain features extracted.
