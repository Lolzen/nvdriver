// SPDX-License-Identifier: MIT
/*
 * The cgroups of the video memory limits (rmapi/memacct.rs), as os-interface.c of 615.71.09 finds them for
 * OS_CGROUP_IMPL_MISC: only the kernel's "misc" controller, from Linux 5.13.
 */
#include <linux/cgroup.h>
#include <linux/err.h>
#include <linux/kconfig.h>
#include <linux/rcupdate.h>
#include <linux/sched.h>
#include <linux/types.h>

bool nv_rs_cgroups_enabled(void);
u64 nv_rs_cgroup_id(int fd, u32 up);

#if IS_ENABLED(CONFIG_CGROUP_MISC)
/* os_cgroup_implementation */
bool nv_rs_cgroups_enabled(void)
{
    return cgroup_subsys_enabled(misc_cgrp_subsys);
}

/* The caller holds a reference to `group` or the RCU read lock; a cgroup keeps its ancestors. */
static u64 nv_rs_cgroup_ancestor_id(struct cgroup *group, u32 up)
{
    while (group && up--)
        group = cgroup_parent(group);
    return group ? cgroup_id(group) : 0;
}

/*
 * The id of the cgroup `up` levels above that of the calling process (`fd` -1, os_cgroup_for_pid) or above the one
 * `fd` names (os_cgroup_get_from_fd); 0 when there is none.
 */
u64 nv_rs_cgroup_id(int fd, u32 up)
{
    struct cgroup *group;
    u64 id;

    if (fd == -1) {
        if (!nv_rs_cgroups_enabled())
            return 0;
        rcu_read_lock();
        id = nv_rs_cgroup_ancestor_id(task_cgroup(current, misc_cgrp_id), up);
        rcu_read_unlock();
        return id;
    }
    group = cgroup_get_from_fd(fd);
    if (IS_ERR(group))
        return 0;
    id = nv_rs_cgroup_ancestor_id(group, up);
    cgroup_put(group);
    return id;
}
#else
bool nv_rs_cgroups_enabled(void)
{
    return false;
}

u64 nv_rs_cgroup_id(int fd, u32 up)
{
    return 0;
}
#endif
