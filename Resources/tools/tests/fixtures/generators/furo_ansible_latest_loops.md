# Loops

Ansible offers the `loop`, `with_<lookup>`, and `until` keywords to execute a task multiple times. Examples of commonly-used loops include changing ownership on several files and/or directories with the [file module](https://docs.ansible.com/ansible/latest/collections/ansible/builtin/file_module.html#file-module), creating multiple users with the [user module](https://docs.ansible.com/ansible/latest/collections/ansible/builtin/user_module.html#user-module), and repeating a polling step until a certain result is reached.

> [!NOTE]
> - We added `loop` in Ansible 2.5. as a simpler way to do loops, but we recommend it for most use cases.
> - We have not deprecated the use of `with_<lookup>` - that syntax will still be valid for the foreseeable future.
> - `loop` and `with_<lookup>` are mutually exclusive. While it is possible to nest them under `until`, this affects each loop iteration.

### Retrying a task until a condition is met

> **Added in version 1.4.**

You can use the `until` keyword to retry a task until a certain condition is met. Here’s an example:

``` yaml
- name: Retry a task until a certain condition is met
  ansible.builtin.shell: /usr/bin/foo
  register: result
  until: result.stdout.find("all systems go") != -1
  retries: 5
  delay: 10
```

This task runs up to 5 times with a delay of 10 seconds between each attempt. If the result of any attempt has “all systems go” in its stdout, the task succeeds. The default value for “retries” is 3 and “delay” is 5.

To see the results of individual retries, run the play with `-vv`.

When you run a task with `until` and register the result as a variable, the registered variable will include a key called “attempts”, which records the number of retries for the task.

If `until` is not specified, the task will retry until the task succeeds but at most `retries` times (New in version 2.16).

You can combine the `until` keyword with `loop` or `with_<lookup>`. The result of the task for each element of the loop is registered in the variable and can be used in the `until` condition. Here is an example:

``` yaml
- name: Retry combined with a loop
  uri:
    url: "https://{{ item }}.ansible.com"
    method: GET
  register: uri_output
  with_items:
  - "galaxy"
  - "docs"
  - "forum"
  - "www"
  retries: 2
  delay: 1
  until: "uri_output.status == 200"
```

> [!NOTE]
> When you use the `timeout` keyword in a loop, it applies to each attempt of the task action. See [TASK_TIMEOUT](https://docs.ansible.com/ansible/latest/reference_appendices/config.html#task-timeout) for more details.

You can use the implicit `_task` variable to access the current result in `until` without registering a variable:

``` yaml
- name: Wait for each service to be ready
  ansible.builtin.command: systemctl is-active {{ item }}
  loop:
    - nginx
    - postgresql
    - redis
  retries: 5
  delay: 2
  until: _task.result.rc == 0
```

> [!NOTE] See also
> - **[Registering variables](https://docs.ansible.com/ansible/latest/playbook_guide/playbooks_variables.html#registered-variables)**
>
>   For more information on the `_task` implicit variable and register projections.

## Adding controls to loops

> **Added in version 2.1.**

The `loop_control` keyword lets you manage your loops in useful ways.

### Extended loop variables

> **Added in version 2.8.**

As of Ansible 2.8, you can get extended loop information using the `extended` option to loop control. This option will expose the following information.

|  |  |
|----|----|
| Variable | Description |
| `ansible_loop.allitems` | The list of all items in the loop |
| `ansible_loop.index` | The current iteration of the loop. (1 indexed) |
| `ansible_loop.index0` | The current iteration of the loop. (0 indexed) |
| `ansible_loop.revindex` | The number of iterations from the end of the loop (1 indexed) |
| `ansible_loop.revindex0` | The number of iterations from the end of the loop (0 indexed) |
| `ansible_loop.first` | `True` if first iteration |
| `ansible_loop.last` | `True` if last iteration |
| `ansible_loop.length` | The number of items in the loop |
| `ansible_loop.previtem` | The item from the previous iteration of the loop. Undefined during the first iteration. |
| `ansible_loop.nextitem` | The item from the following iteration of the loop. Undefined during the last iteration. |

``` yaml
loop_control:
  extended: true
```

> [!NOTE]
> When using `loop_control.extended` more memory will be utilized on the control node. This is a result of `ansible_loop.allitems` containing a reference to the full loop data for every loop. When serializing the results for display in callback plugins within the main ansible process, these references may be dereferenced causing memory usage to increase.

> **Added in version 2.14.**

To disable the `ansible_loop.allitems` item, to reduce memory consumption, set `loop_control.extended_allitems: false`.

``` yaml
loop_control:
  extended: true
  extended_allitems: false
```

### with_random_choice

`with_random_choice` is replaced by just use of the `random` filter, without need of `loop`.

``` yaml
- name: with_random_choice
  ansible.builtin.debug:
    msg: "{{ item }}"
  with_random_choice: "{{ my_list }}"

- name: with_random_choice -> loop (No loop is needed here)
  ansible.builtin.debug:
    msg: "{{ my_list|random }}"
  tags: random
```

> [!NOTE] See also
> - **[Ansible playbooks](https://docs.ansible.com/ansible/latest/playbook_guide/playbooks_intro.html#about-playbooks)**
>
>   An introduction to playbooks
>
> - **[Roles](https://docs.ansible.com/ansible/latest/playbook_guide/playbooks_reuse_roles.html#playbooks-reuse-roles)**
>
>   Playbook organization by roles
>
> - **[General tips](https://docs.ansible.com/ansible/latest/tips_tricks/ansible_tips_tricks.html#tips-and-tricks)**
>
>   Tips and tricks for playbooks
>
> - **[Conditionals](https://docs.ansible.com/ansible/latest/playbook_guide/playbooks_conditionals.html#playbooks-conditionals)**
>
>   Conditional statements in playbooks
>
> - **[Using variables](https://docs.ansible.com/ansible/latest/playbook_guide/playbooks_variables.html#playbooks-variables)**
>
>   All about variables
>
> - **[Communication](https://docs.ansible.com/ansible/latest/community/communication.html#communication)**
>
>   Got questions? Need help? Want to share your ideas? Visit the Ansible communication guide
