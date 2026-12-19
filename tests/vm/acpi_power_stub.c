// SPDX-License-Identifier: MIT
/* The EDU guest module links rmapi_node.c without acpi_power_adapter.c: the
 * guest has no NVPCF device, so the procfs power report reads "unsupported". */
#include <linux/types.h>

#include "acpi_power_adapter.h"

bool nv_rs_acpi_nvpcf_present(void)
{
    return false;
}
