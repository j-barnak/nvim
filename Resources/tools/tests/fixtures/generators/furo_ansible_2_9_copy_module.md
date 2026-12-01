# copy – Copy files to remote locations

## Synopsis

- The `copy` module copies a file from the local or remote machine to a location on the remote machine.
- Use the [fetch](https://docs.ansible.com/ansible/2.9/modules/fetch_module.html#fetch-module) module to copy files from remote locations to the local box.
- If you need variable interpolation in copied files, use the [template](https://docs.ansible.com/ansible/2.9/modules/template_module.html#template-module) module. Using a variable in the `content` field will result in unpredictable output.
- For Windows targets, use the [win_copy](https://docs.ansible.com/ansible/2.9/modules/win_copy_module.html#win-copy-module) module instead.

## Parameters

- **attributes** (string)

  The attributes the resulting file or directory should have.

  To get supported flags look at the man page for *chattr* on the target system.

  This string should contain the attributes in the same order as the one displayed by *lsattr*.

  The `=` operator is assumed as default, otherwise `+` or `-` operators need to be included in the string.

  aliases: attr

- **backup** (boolean)

  **Choices:**

  - **no** ←
  - yes

  Create a backup file including the timestamp information so you can get the original file back if you somehow clobbered it incorrectly.

- **checksum** (string, added in 2.5)

  SHA1 checksum of the file being transferred.

  Used to validate that the copy of the file was successful.

  If this is not provided, ansible will use the local calculated checksum of the src file.

- **content** (string)

  When used instead of `src`, sets the contents of a file directly to the specified value.

  Works only when `dest` is a file. Creates the file if it does not exist.

  For advanced formatting or if `content` contains a variable, use the template module.

- **decrypt** (boolean, added in 2.4)

  **Choices:**

  - no
  - **yes** ←

  This option controls the autodecryption of source files using vault.

## Notes

> [!NOTE]
> - The [copy](#copy-module) module recursively copy facility does not scale to lots (>hundreds) of files.

## See Also

> [!NOTE] See also
> - **[assemble – Assemble configuration files from fragments](https://docs.ansible.com/ansible/2.9/modules/assemble_module.html#assemble-module)**
>
>   The official documentation on the **assemble** module.
>
> - **[fetch – Fetch files from remote nodes](https://docs.ansible.com/ansible/2.9/modules/fetch_module.html#fetch-module)**
>
>   The official documentation on the **fetch** module.
>
> - **[file – Manage files and file properties](https://docs.ansible.com/ansible/2.9/modules/file_module.html#file-module)**
>
>   The official documentation on the **file** module.
>
> - **[synchronize – A wrapper around rsync to make common tasks in your playbooks quick and easy](https://docs.ansible.com/ansible/2.9/modules/synchronize_module.html#synchronize-module)**
>
>   The official documentation on the **synchronize** module.
>
> - **[template – Template a file out to a remote server](https://docs.ansible.com/ansible/2.9/modules/template_module.html#template-module)**
>
>   The official documentation on the **template** module.
>
> - **[win_copy – Copies files to remote locations on windows hosts](https://docs.ansible.com/ansible/2.9/modules/win_copy_module.html#win-copy-module)**
>
>   The official documentation on the **win_copy** module.

## Return Values

Common return values are documented [here](https://docs.ansible.com/ansible/2.9/reference_appendices/common_return_values.html#common-return-values), the following are the fields unique to this module:

- **backup_file** (string)

  **Returned:** changed and if backup=yes

  Name of backup file created

  **Sample:**

  /path/to/file.txt.2015-02-12@22:09~

- **checksum** (string)

  **Returned:** success

  SHA1 checksum of the file after running copy

  **Sample:**

  6e642bb8dd5c2e027bf21dd923337cbb4214f827

## Status

- This module is guaranteed to have backward compatible interface changes going forward. *[stableinterface]*
- This module is [maintained by the Ansible Core Team](https://docs.ansible.com/ansible/2.9/user_guide/modules_support.html#modules-support). *[core]*

### Red Hat Support

More information about Red Hat’s support of this module is available from this [Red Hat Knowledge Base article](https://access.redhat.com/articles/3166901).

### Authors

- Ansible Core Team
- Michael DeHaan
