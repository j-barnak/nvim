# volatility3.framework.interfaces.plugins module

Plugins are the *functions* of the volatility framework.

They are called and carry out some algorithms on data stored in layers using objects constructed from symbols.

## `class FileHandlerInterface(filename)` [source](https://volatility3.readthedocs.io/en/latest/_modules/volatility3/framework/interfaces/plugins.html#FileHandlerInterface)

### `abstractmethod close()` [source](https://volatility3.readthedocs.io/en/latest/_modules/volatility3/framework/interfaces/plugins.html#FileHandlerInterface.close)

Method that commits the file and fixes the final filename for use

### `closed`

### `seek(offset, whence=0, /)`

Change the stream position to the given byte offset.

> - **offset**
>
>   The stream position, relative to ‘whence’.
>
> - **whence**
>
>   The relative position to seek from.

The offset is interpreted relative to the position indicated by whence. Values for whence are:

- os.SEEK_SET or 0 – start of stream (the default); offset should be zero or positive
- os.SEEK_CUR or 1 – current stream position; offset may be negative
- os.SEEK_END or 2 – end of stream; offset is usually negative

Return the new absolute position.

## `class PluginInterface(context, config_path, progress_callback=None)` [source](https://volatility3.readthedocs.io/en/latest/_modules/volatility3/framework/interfaces/plugins.html#PluginInterface)

Bases: [`ConfigurableInterface`](https://volatility3.readthedocs.io/en/latest/volatility3.framework.interfaces.configuration.html#volatility3.framework.interfaces.configuration.ConfigurableInterface), [`VersionableInterface`](https://volatility3.readthedocs.io/en/latest/volatility3.framework.interfaces.configuration.html#volatility3.framework.interfaces.configuration.VersionableInterface)

Class that defines the basic interface that all Plugins must maintain.

The constructor must only take a *context* and *config_path*, so that plugins can be launched automatically. As such all configuration information must be provided through the requirements and configuration information in the context it is passed.

**Parameters:**

- **context** ([`ContextInterface`](https://volatility3.readthedocs.io/en/latest/volatility3.framework.interfaces.context.html#volatility3.framework.interfaces.context.ContextInterface)) – The context that the plugin will operate within
- **config_path** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The path to configuration data within the context configuration data
- **progress_callback** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`float`](https://docs.python.org/3/builtins/functions.html#float), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`None`](https://docs.python.org/3/builtins/constants.html#None)]]) – A callable that can provide feedback at progress points

### `property config: HierarchicalDict`

The Hierarchical configuration Dictionary for this Configurable object.

### `abstractmethod run()` [source](https://volatility3.readthedocs.io/en/latest/_modules/volatility3/framework/interfaces/plugins.html#PluginInterface.run)

Executes the functionality of the code.

> [!NOTE]
> This method expects *self.validate* to have been called to ensure all necessary options have been provided

**Return type:** [`TreeGrid`](https://volatility3.readthedocs.io/en/latest/volatility3.framework.interfaces.renderers.html#volatility3.framework.interfaces.renderers.TreeGrid)

**Returns:** A TreeGrid object that can then be passed to a Renderer.

### `classmethod unsatisfied(context, config_path)`

Returns a list of the names of all unsatisfied requirements.

Since a satisfied set of requirements will return [], it can be used in tests as follows:

``` python
unmet = configurable.unsatisfied(context, config_path)
if unmet:
    raise RuntimeError("Unsatisfied requirements: {}".format(unmet)
```

**Return type:** [`Dict`](https://docs.python.org/3/library/typing.html#typing.Dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`RequirementInterface`](https://volatility3.readthedocs.io/en/latest/volatility3.framework.interfaces.configuration.html#volatility3.framework.interfaces.configuration.RequirementInterface)]

### `version = (0, 0, 0)`
