.. _tags:

****
Tags
****

If you have a large playbook, it may be useful to run only specific parts of it instead of running the entire playbook. You can do this with Ansible tags. Using tags to execute or skip selected tasks is a two-step process:

   #. Add tags to your tasks, either individually or with tag inheritance from a block, play, role, or import.
   #. Select or skip tags when you run your playbook.

.. note::
    The ``tags`` keyword is part of 'pre processing' the playbook and has high precedence when deciding what tasks are available to consider for execution.

.. contents::
   :local:


Adding tags with the tags keyword
=================================

You can add tags to a single task or include. You can also add tags to multiple tasks by defining them at the level of a block, play, role, or import. The keyword ``tags`` addresses all these use cases. The ``tags`` keyword always defines tags and adds them to tasks; it does not select or skip tasks for execution. You can only select or skip tasks based on tags at the command line when you run a playbook. See :ref:`using_tags` for more details.

Adding tags to individual tasks
-------------------------------

At the simplest level, you can apply one or more tags to an individual task. You can add tags to tasks in playbooks, in task files, or within a role. Here is an example that tags two tasks with different tags:

.. code-block:: yaml

   tasks:
   - name: Install the servers
     ansible.builtin.yum:
       name:
       - httpd
       - memcached
       state: present
     tags:
     - packages
     - webservers

   - name: Configure the service
     ansible.builtin.template:
       src: templates/src.j2
       dest: /etc/foo.conf
     tags:
     - configuration

You can apply the same tag to more than one individual task. This example tags several tasks with the same tag, "ntp":

.. code-block:: yaml

   ---
   # file: roles/common/tasks/main.yml

   - name: Install ntp
     ansible.builtin.yum:
       name: ntp
       state: present
     tags: ntp
