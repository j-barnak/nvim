# drvector.h File Reference

Header for DynamoRIO DrVector Extension.

## Data Structures

- [`struct _drvector_config_t`](https://dynamorio.org/struct__drvector__config__t.html)
- [`struct _drvector_t`](https://dynamorio.org/struct__drvector__t.html)

## Typedefs

- [`typedef struct _drvector_config_t drvector_config_t`](https://dynamorio.org/group__drcontainers.html#ga299ffcce5c591c3664ade219fa24305c)
- [`typedef struct _drvector_t drvector_t`](https://dynamorio.org/group__drcontainers.html#gad6c70a83ab635d96376710bffe4e4ced)

## Functions

- [`bool drvector_init_ex(drvector_t *vec, uint initial_capacity, bool synch, void(*free_data_func)(void *), drvector_config_t *config)`](https://dynamorio.org/group__drcontainers.html#gafc8c2293e2712d00a4aa81668e7fdfab)
- [`bool drvector_init(drvector_t *vec, uint initial_capacity, bool synch, void(*free_data_func)(void *))`](https://dynamorio.org/group__drcontainers.html#gae5206874469dc2551dad9e8f375e87df)
- [`void * drvector_get_entry(drvector_t *vec, uint idx)`](https://dynamorio.org/group__drcontainers.html#gaa578776ea720fb04c87ac04181d89f4e)
- [`bool drvector_set_entry(drvector_t *vec, uint idx, void *data)`](https://dynamorio.org/group__drcontainers.html#ga70494a642307dd41ad8b6a754fcea9c8)
- [`bool drvector_append(drvector_t *vec, void *data)`](https://dynamorio.org/group__drcontainers.html#ga380b542d2b8b997ded501df7f54b6919)
- [`bool drvector_delete(drvector_t *vec)`](https://dynamorio.org/group__drcontainers.html#ga2e5949b592508c61e35ec14bfa731d62)
- [`bool drvector_clear(drvector_t *vec)`](https://dynamorio.org/group__drcontainers.html#ga79924fa050e3c76126eeb3865a66265a)
- [`void drvector_lock(drvector_t *vec)`](https://dynamorio.org/group__drcontainers.html#gacf1b3d3080e42bc98cddc75d675cd786)
- [`void drvector_unlock(drvector_t *vec)`](https://dynamorio.org/group__drcontainers.html#ga752060ab72ce4d597fed7684332bba5b)

## Detailed Description

Header for DynamoRIO DrVector Extension.
