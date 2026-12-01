# Podman: Python scripting for Podman services

[![](https://img.shields.io/pypi/l/podman.svg)](https://pypi.org/project/podman/) [![](https://img.shields.io/pypi/wheel/podman.svg)](https://pypi.org/project/podman/) [![](https://img.shields.io/pypi/pyversions/podman.svg)](https://pypi.org/project/podman/)

PodmanPy is a Python3 module that allows you to write Python scripts that access resources maintained by a Podman service. It leverages the Podman service RESTful API.

Podman services are addressed using a URL where the scheme signals to the client how to connect to service. Supported schemes are: `http+ssh`, `http+unix` or `tcp`. Formats are the following styles:

> - `http+ssh://[<login>@]<hostname>[:<port>]/<full filesystem path>`
>   - `http+ssh://alice@api.example:22/run/user/1000/podman/podman.sock`
>
>   - The scheme `ssh` is excepted as an alias
> - `http+unix://<full filesystem path>`
>   - `http+unix:///run/podman/podman.sock`
>
>   - The scheme `unix` is excepted as an alias
> - `tcp://<hostname>:<port>`
>   - `tcp://api.example:8888`

## Example

``` python
import podman

with podman.PodmanClient() as client:
    if client.ping():
        images = client.images.list()
        for image in images:
            print(image.id)
```

# Indices and tables

- [Index](https://podman-py.readthedocs.io/en/latest/genindex.html)
- [Module Index](https://podman-py.readthedocs.io/en/latest/py-modindex.html)
- [Search Page](https://podman-py.readthedocs.io/en/latest/search.html)
