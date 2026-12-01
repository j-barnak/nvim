.. _tips_and_tricks:

General tips
============

These concepts apply to all Ansible activities and artifacts.

Keep it simple
--------------

Whenever you can, do things simply.

Use advanced features only when necessary, and select the feature that best matches your use case.
For example, you will probably not need ``vars``, ``vars_files``, ``vars_prompt`` and ``--extra-vars`` all at once, while also using an external inventory file.

If something feels complicated, it probably is. Take the time to look for a simpler solution.

Use version control
-------------------

Keep your playbooks, roles, inventory, and variables files in ``git`` or another version control system and make commits with meaningful comments to the repository when you make changes.
Version control gives you an audit trail describing when and why you changed the rules that automate your infrastructure.

Customize the CLI output
-------------------------

You can change the output from Ansible CLI commands using :ref:`callback_plugins`.

Avoid configuration-dependent content
-------------------------------------

To ensure that your automation project is easy to understand, modify, and share with others, you should avoid configuration-dependent content. For example, rather than referencing an ``ansible.cfg`` as the root of a project, you can use magic variables such as ``playbook_dir`` or ``role_name`` to determine paths relative to known locations within your project directory. This can help to keep automation content flexible, reusable, and easy to maintain. For more information, see :ref:`special variables<special_variables>`.

.. _playbook_tips:

Playbook tips
=============

These tips help make playbooks and roles easier to read, maintain, and debug.

Use whitespace
--------------

Generous use of whitespace, for example, a blank line before each block or task, makes a playbook easy to scan.

Always name plays, tasks, and blocks
------------------------------------

Play, task, and block ``- name:``'s are optional, but extremely useful. In its output, Ansible shows you the name of each named entity it runs.
Choose names that describe what each play, task, and block does and why.

Always mention the state
------------------------

For many modules, the ``state`` parameter is optional.

Different modules have different default settings for ``state``, and some modules support several ``state`` settings.
Explicitly setting ``state: present`` or ``state: absent`` makes playbooks and roles clearer.

Use comments
