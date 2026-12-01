# ansible.builtin.copy module – Copy files to remote locations

> [!NOTE]
> This module is part of `ansible-core` and included in all Ansible installations. In most cases, you can use the short module name `copy` even without specifying the [collections keyword](https://docs.ansible.com/ansible/latest/collections_guide/collections_using_playbooks.html#collections-keyword). However, we recommend you use the [Fully Qualified Collection Name (FQCN)](https://docs.ansible.com/ansible/latest/reference_appendices/glossary.html#term-Fully-Qualified-Collection-Name-FQCN) `ansible.builtin.copy` for easy linking to the module documentation and to avoid conflicting with other collections that may have the same module name.

## Synopsis

- The [ansible.builtin.copy](#ansible-collections-ansible-builtin-copy-module) module copies a file or a directory structure from the local or remote machine to a location on the remote machine. File system meta-information (permissions, ownership, etc.) may be set, even when the file or directory already exists on the target system. Some meta-information may be copied on request.
- Get meta-information with the [ansible.builtin.stat](https://docs.ansible.com/ansible/latest/collections/ansible/builtin/stat_module.html#ansible-collections-ansible-builtin-stat-module) module.
- Set meta-information with the [ansible.builtin.file](https://docs.ansible.com/ansible/latest/collections/ansible/builtin/file_module.html#ansible-collections-ansible-builtin-file-module) module.
- Use the [ansible.builtin.fetch](https://docs.ansible.com/ansible/latest/collections/ansible/builtin/fetch_module.html#ansible-collections-ansible-builtin-fetch-module) module to copy files from remote locations to the local box.
- If you need variable interpolation in copied files, use the [ansible.builtin.template](https://docs.ansible.com/ansible/latest/collections/ansible/builtin/template_module.html#ansible-collections-ansible-builtin-template-module) module. Using a variable with the `content` parameter produces unpredictable results.
- For Windows targets, use the [ansible.windows.win_copy](https://docs.ansible.com/ansible/latest/collections/ansible/windows/win_copy_module.html#ansible-collections-ansible-windows-win-copy-module) module instead.

> [!NOTE]
> This module has a corresponding [action plugin](https://docs.ansible.com/ansible/latest/plugins/action.html#action-plugins).

## Parameters

- **attributes** (aliases: attr, string)

  The attributes the resulting filesystem object should have.

  To get supported flags look at the man page for `chattr` on the target system.

  This string should contain the attributes in the same order as the one displayed by `lsattr`.

  The `=` operator is assumed as default, otherwise `+` or `-` operators need to be included in the string.

- **backup** (boolean)

  Create a backup file including the timestamp information so you can get the original file back if you somehow clobbered it incorrectly.

  **Choices:**

  - `false` ← (default)
  - `true`

- **checksum** (string)

  SHA1 checksum of the file being transferred.

  Used to validate that the copy of the file was successful.

  If this is not provided, ansible will use the local calculated checksum of the src file.

- **content** (string)

  When used instead of `src`, sets the contents of a file directly to the specified value.

  Works only when `dest` is a file. Creates the file if it does not exist.

  For advanced formatting or if `content` contains a variable, use the [ansible.builtin.template](https://docs.ansible.com/ansible/latest/collections/ansible/builtin/template_module.html#ansible-collections-ansible-builtin-template-module) module.

- **decrypt** (boolean)

  This option controls the auto-decryption of source files using vault.

  **Choices:**

  - `false`
  - `true` ← (default)

## Attributes

- **action**

  **Support:** **full**

  Indicates this has a corresponding action plugin so some parts of the options can be executed on the controller

- **async**

  **Support:** **none**

  Supports being used with the `async` keyword

- **bypass_host_loop**

  **Support:** **none**

  Forces a ‘global’ task that does not execute per host, this bypasses per host templating and serial, throttle and other loop considerations

  Conditionals will work as if `run_once` is being used, variables used will be from the first available host

  This action will not work normally outside of lockstep strategies

- **check_mode**

  **Support:** **full**

  Can run in check_mode and return changed status prediction without modifying target, if not supported the action will be skipped.

- **diff_mode**

  **Support:** **full**

  Will return details on what has changed (or possibly needs changing in check_mode), when in diff mode

- **platform**

  **Platform:** **posix**

  Target OS/families that can be operated against

- **safe_file_operations**

  **Support:** **full**

  Uses Ansible’s strict file operation functions to ensure proper permissions and avoid data corruption

- **vault**

  **Support:** **full**

  Can automatically decrypt Ansible vaulted files

## Notes

> [!NOTE]
> - The [ansible.builtin.copy](#ansible-collections-ansible-builtin-copy-module) module recursively copy facility does not scale to lots (>hundreds) of files.

## See Also

> [!NOTE] See also
> - **[ansible.builtin.assemble](https://docs.ansible.com/ansible/latest/collections/ansible/builtin/assemble_module.html#ansible-collections-ansible-builtin-assemble-module)**
>
>   Assemble configuration files from fragments.
>
> - **[ansible.builtin.fetch](https://docs.ansible.com/ansible/latest/collections/ansible/builtin/fetch_module.html#ansible-collections-ansible-builtin-fetch-module)**
>
>   Fetch files from remote nodes.
>
> - **[ansible.builtin.file](https://docs.ansible.com/ansible/latest/collections/ansible/builtin/file_module.html#ansible-collections-ansible-builtin-file-module)**
>
>   Manage files and file properties.
>
> - **[ansible.builtin.template](https://docs.ansible.com/ansible/latest/collections/ansible/builtin/template_module.html#ansible-collections-ansible-builtin-template-module)**
>
>   Template a file out to a target host.
>
> - **[ansible.posix.synchronize](https://docs.ansible.com/ansible/latest/collections/ansible/posix/synchronize_module.html#ansible-collections-ansible-posix-synchronize-module)**
>
>   A wrapper around rsync to make common tasks in your playbooks quick and easy.
>
> - **[ansible.windows.win_copy](https://docs.ansible.com/ansible/latest/collections/ansible/windows/win_copy_module.html#ansible-collections-ansible-windows-win-copy-module)**
>
>   Copies files to remote locations on windows hosts.

## Return Values

Common return values are documented [here](https://docs.ansible.com/ansible/latest/reference_appendices/common_return_values.html#common-return-values), the following are the fields unique to this module:

- **backup_file** (string)

  Name of backup file created.

  **Returned:** changed and if backup=yes

  **Sample:** `"/path/to/file.txt.2015-02-12@22:09~"`

- **checksum** (string)

  SHA1 checksum of the file after running copy.

  **Returned:** success

  **Sample:** `"6e642bb8dd5c2e027bf21dd923337cbb4214f827"`

### Authors

- Ansible Core Team
- Michael DeHaan

### Collection links

- [Issue Tracker](https://github.com/ansible/ansible/issues)
- [Repository (Sources)](https://github.com/ansible/ansible)
- [Communication](https://docs.ansible.com/ansible/latest/collections/ansible/builtin/index.html#communication-for-ansible-builtin)
