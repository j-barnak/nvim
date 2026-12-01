.. _playbooks_prompts:

**************************
Interactive input: prompts
**************************

If you want your playbook to prompt the user for certain input, add a 'vars_prompt' section. Prompting the user for variables lets you avoid recording sensitive data like passwords. In addition to security, prompts support flexibility. For example, if you use one playbook across multiple software releases, you could prompt for the particular release version.

.. contents::
   :local:

Here is a most basic example:

.. code-block:: yaml

    ---
    - hosts: all
      vars_prompt:

        - name: username
          prompt: What is your username?
          private: false

        - name: password
          prompt: What is your password?

      tasks:

        - name: Print a message
          ansible.builtin.debug:
            msg: 'Logging in as {{ username }}'

The user input is hidden by default but it can be made visible by setting ``private: false``.

.. note::
    Prompts for individual ``vars_prompt`` variables will be skipped for any variable that is already defined through the command line ``--extra-vars`` option, or when running from a non-interactive session (such as cron or Ansible AWX). See :ref:`passing_variables_on_the_command_line`.

If you have a variable that changes infrequently, you can provide a default value that can be overridden.

.. code-block:: yaml

   vars_prompt:

     - name: release_version
       prompt: Product release version
       default: "1.0"

Hashing values supplied by ``vars_prompt``
------------------------------------------

You can hash the entered value so you can use it, for example, with the user module to define a password:

.. code-block:: yaml

   vars_prompt:

     - name: my_password2
       prompt: Enter password2
       private: true
       encrypt: sha512_crypt
