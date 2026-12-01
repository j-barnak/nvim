# DAMON: Data Access Monitoring

> A lightweight, accurate, and scalable kernel framework for observing how memory is accessed — and acting on that knowledge

### Regions: The Unit of Monitoring

DAMON divides a monitoring target's address space into a list of `struct damon_region` objects. Each region represents a contiguous address range `[ar.start, ar.end)` and carries:

- `nr_accesses` — how many sampling intervals detected an access in the current aggregation window
- `nr_accesses_bp` — a basis-point (1/10,000) moving-average version updated every sample interval, useful when you cannot wait for a full aggregation to elapse
- `age` — how many aggregation intervals the region's access frequency has stayed roughly the same; resets to zero when access frequency changes significantly
- `sampling_addr` — the specific address within the region that will be checked for access next interval

For virtual address monitoring (`DAMON_OPS_VADDR`), DAMON initialises regions from the process's VMAs. For physical address monitoring (`DAMON_OPS_PADDR`), regions are initialised to cover the target physical address range.

### The `damon_ctx` Structure

Every monitoring session is anchored by a `struct damon_ctx` (`include/linux/damon.h`):

```
struct damon_ctx {
    struct damon_attrs attrs;         /* sample/aggr/update intervals, nr_regions */
    struct damon_operations ops;      /* pluggable ops set (vaddr/paddr) */
    unsigned long addr_unit;          /* scale factor for core-to-ops address conversion */
    unsigned long min_region_sz;      /* minimum region size (DAMON_MIN_REGION_SZ) */
    struct list_head adaptive_targets;/* list of damon_target */
    struct list_head schemes;         /* list of damos */
    struct task_struct *kdamond;      /* the monitoring thread */
    /* ... private fields ... */
};
```

### Actions

The `enum damos_action` values and their effects:

| Action | Effect |
|----|----|
| `DAMOS_WILLNEED` | `madvise(MADV_WILLNEED)` — prefetch the region |
| `DAMOS_COLD` | `madvise(MADV_COLD)` — deactivate pages (move toward LRU tail) |
| `DAMOS_PAGEOUT` | Reclaim (page out) the region |
| `DAMOS_HUGEPAGE` | `madvise(MADV_HUGEPAGE)` — promote to THP |
| `DAMOS_NOHUGEPAGE` | `madvise(MADV_NOHUGEPAGE)` — demote from THP |
| `DAMOS_LRU_PRIO` | Prioritize region on its LRU lists (move to active) |
| `DAMOS_LRU_DEPRIO` | Deprioritize region on its LRU lists (move to inactive) |
| `DAMOS_MIGRATE_HOT` | Migrate region to a faster NUMA node (warmer regions first) |
| `DAMOS_MIGRATE_COLD` | Migrate region to a slower NUMA node (colder regions first) |
| `DAMOS_STAT` | No action — only update statistics counters |

> [!WARNING] DAMOS_PAGEOUT does not demote
> `DAMOS_PAGEOUT` reclaims pages to swap. It does **not** demote to a slower NUMA tier. For tiered-memory demotion use `DAMOS_MIGRATE_COLD`.

### kdamond State Commands

Write one of these strings to `kdamonds/0/state`:

| Command | Effect |
|----|----|
| `on` | Start the kdamond thread |
| `off` | Stop the kdamond thread |
| `commit` | Apply updated parameters to a running kdamond |
| `commit_schemes_quota_goals` | Push updated quota goal `current_value` fields to the kernel |
| `update_schemes_stats` | Refresh the `stats/` files from kernel state |
| `update_schemes_tried_bytes` | Refresh `tried_regions/total_bytes` |
| `update_schemes_tried_regions` | Populate `tried_regions/` with current matching regions |
| `clear_schemes_tried_regions` | Remove all entries from `tried_regions/` |
| `update_schemes_effective_quotas` | Refresh `quotas/effective_bytes` |
| `update_tuned_intervals` | Refresh `intervals/` with auto-tuned values |

------------------------------------------------------------------------

### CONFIG_DAMON_STAT

`DAMON_STAT` (`mm/damon/stat.c`) runs DAMON against the physical address space and exposes aggregated access statistics as simple metrics, useful for observability without taking any memory management action.

**Kernel config**: `CONFIG_DAMON_STAT`

`CONFIG_DAMON_STAT_ENABLED_DEFAULT` controls whether it starts automatically at boot.
