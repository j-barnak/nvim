.. _playbooks_advanced_syntax:

************************
Advanced playbook syntax
************************

The advanced YAML syntax examples on this page give you more control over the data placed in YAML files used by Ansible.
You can find additional information about Python-specific YAML in the official `PyYAML Documentation <https://pyyaml.org/wiki/PyYAMLDocumentation#YAMLtagsandPythontypes>`_.

.. _unsafe_strings:

Unsafe or raw strings
=====================

When handling values returned by lookup plugins, Ansible uses a data type called ``unsafe`` to block templating. Marking data as unsafe prevents malicious users from abusing Jinja2 templates to execute arbitrary code on target machines. The Ansible implementation ensures that unsafe values are never templated. It is more comprehensive than escaping Jinja2 with ``{% raw %} ... {% endraw %}`` tags.

You can use the same ``unsafe`` data type in variables you define, to prevent templating errors and information disclosure. You can mark values supplied by :ref:`vars_prompts<unsafe_prompts>` as unsafe. You can also use ``unsafe`` in playbooks. The most common use cases include passwords that allow special characters like ``{`` or ``%``, and JSON arguments that look like templates but should not be templated. For example:

.. code-block:: yaml

    ---
    mypassword: !unsafe 234%234{435lkj{{lkjsdf

In a playbook:

.. code-block:: yaml

    ---
    hosts: all
    vars:
      my_unsafe_variable: !unsafe 'unsafe % value'
    tasks:
        ...

For complex variables such as hashes or arrays, use ``!unsafe`` on the individual elements:

.. code-block:: yaml

    ---
    my_unsafe_array:
      - !unsafe 'unsafe element'
      - 'safe element'

    my_unsafe_hash:
      unsafe_key: !unsafe 'unsafe value'

.. _anchors_and_aliases:

YAML anchors and aliases: sharing variable values
=================================================

`YAML anchors and aliases <https://yaml.org/spec/1.2/spec.html#id2765878>`_ help you define, maintain, and flexibly use shared variable values.
You define an anchor with ``&``, then refer to it using an alias, denoted with ``*``. Here's an example that sets three values with an anchor, uses two of those values with an alias, and overrides the third value:

.. code-block:: yaml

    ---
    # ...
    vars:
      app1:
