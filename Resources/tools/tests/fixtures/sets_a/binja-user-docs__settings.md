# Settings

## Settings UI

![settings](https://docs.binary.ninja/img/settings.png)

Binary Ninja's settings are accessible via `[CMD/CTRL] ,` or `[CMD/CTRL] .` (which auto-selects the current BinaryView's scope). These settings provide extensive customization options for both the user interface and analysis functionality.

## Settings Scopes

There are several scopes available for settings:

- **User Settings** - Settings that apply globally and override the defaults. These settings are stored in `settings.json` within the [User Folder](https://docs.binary.ninja/guide/index.html#user-folder).
- **Project Settings** - Settings which only apply if a project is opened. These settings are stored in `.binaryninja/settings.json` within a Project Folder. Project Folders can exist anywhere except within the User Folder. These settings apply to all files contained in the Project Folder and override the default and user settings. In order to activate this feature, select the Project Settings tab and a clickable "Open Project" link will appear at the top right of the view. Clicking this will create `.binaryninja/settings.json` in the folder of the currently selected binary view. If it already exists, this link will be replaced with the path of the project folder.
- **Resource Settings** - Settings which only apply to a specific resource (BinaryView or Function) within a file. These settings persist in a Binary Ninja Database (.bndb) database or ephemerally in a BinaryView/Function object if a database does not yet exist for a file.

> [!TIP]
> Both the *Project* and *Resource* tabs have a drop down indicator (▾) for selecting which project or resource settings to modify.

### Filter Keywords

The settings UI supports several filter tags to help find specific settings:

- `@default` - Shows settings that are in the default scope
- `@user` - Shows settings changed by the user
- `@project` - Shows project-scoped settings
- `@resource` - Shows resource-scoped settings (BinaryView or Function-specific)
- `@modified` - Shows settings changed from their default values

### Resource Settings (Function)

The first section contains special analysis settings designed to be changed per-function. Binary Ninja supports function-level settings for fine-grained control over analysis parameters. Unlike BinaryView Resource settings which store a complete copy of all analysis settings, Function Resource settings use an inheritance-based storage model. Each function inherits settings from its BinaryView by default, and only stores settings in its own cache when customization is needed for that specific function.

Function Resource settings can also be accessed programmatically using the [Settings API](https://api.binary.ninja/binaryninja.settings-module.html) with a Function object as the resource parameter.

> [!NOTE]
> Function-specific Resource settings are not currently accessible in the Settings UI Resource dropdown tab.

#### Using Quick Settings

1.  Toggle settings as needed in the Function Settings menu. These changes apply only to the current function's settings scope.
2.  Select `Reset Settings` to clear the function settings and revert to inherited settings from the BinaryView.

#### Adding Quick Settings

1.  Open the Settings UI
2.  Right-click any boolean setting
3.  Select `Add to Quick Settings` to add it to the quick access menu

### KCView Load Settings

| Category | Setting | Description | Type | Default | Scope | Key |
|----|----|----|----|----|----|----|
| loader.kc | Image Auto-Load Regex Pattern | A regex pattern to auto load matching images at the end of view init, defaults to the system_c image only. | `string` |  | [`SettingsProjectScope`, `SettingsResourceScope`, `SettingsUserScope`] | KCView.loader.kc.autoLoadPattern |
| loader.kc | Process Mach-O Function Starts Tables | Add function starts sourced from the Function Starts tables to the core for analysis. | `boolean` | `True` | [`SettingsProjectScope`, `SettingsResourceScope`, `SettingsUserScope`] | KCView.loader.kc.processFunctionStarts |

### Mach-O Load Settings

| Category | Setting | Description | Type | Default | Scope | Key |
|----|----|----|----|----|----|----|
| loader.macho | Process Mach-O Function Starts Table | Add function starts sourced from the Function Starts table to the core for analysis. | `boolean` | `True` | [`SettingsProjectScope`, `SettingsResourceScope`, `SettingsUserScope`] | Mach-O.loader.macho.processFunctionStarts |
