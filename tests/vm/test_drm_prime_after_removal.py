"""A PRIME importer or kernel vmap of system memory still gets the object's pages after the GPU's removal."""

import subprocess
import tempfile
import unittest
from pathlib import Path

if __package__:
    from .cc_helper import cc_cmd, run_probe
    from .test_drm_wayland_syncobj import extract_function
else:
    from cc_helper import cc_cmd, run_probe
    from test_drm_wayland_syncobj import extract_function


DRIVER = Path(__file__).resolve().parents[2] / "kernel-open/nvidia-drm/nvidia_rs_drm.c"
MOCK = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
typedef uint32_t u32;
#define ERR_PTR(error) ((void *)(intptr_t)(error))
enum { NV_RS_GEM_NVKMS, NV_RS_GEM_DMABUF, NV_RS_GEM_USERMEMORY };
struct page { int unused; };
struct sg_table { struct page **pages; unsigned int count; };
struct iosys_map { void *vaddr; };
struct mutex { int held; };
static void mutex_lock(struct mutex *lock) { assert(!lock->held); lock->held = 1; }
static void mutex_unlock(struct mutex *lock) { assert(lock->held); lock->held = 0; }
struct nv_rs_kms_device { int unused; };
struct nv_rs_kms_memory { bool is_vidmem; struct page **pages; u32 page_count; };
struct nv_rs_drm_device { struct nv_rs_kms_device *kms_dev; struct mutex gem_lock; };
struct drm_device { int unused; };
struct drm_gem_object { struct drm_device *dev; };
struct nv_rs_gem_object {
    struct drm_gem_object base;
    int kind;
    struct nv_rs_drm_device *nv_dev;
    struct nv_rs_kms_memory *kms_mem;
    struct page **user_pages;
    unsigned long user_pages_count;
};
#define to_nv_gem(obj) ((struct nv_rs_gem_object *)(obj))
static int sections;
static struct nv_rs_kms_device *nv_rs_kms_enter(struct nv_rs_drm_device *nv_dev, int *idx) {
    *idx = 7;
    sections++;
    return nv_dev->kms_dev;
}
static void nv_rs_kms_exit(int idx) { assert(idx == 7); sections--; }
static struct sg_table table;
static struct sg_table *drm_prime_pages_to_sg(struct drm_device *dev, struct page **pages, unsigned int count) {
    assert(dev && pages && count);
    table = (struct sg_table) { pages, count };
    return &table;
}
/* the mapping itself: tests/vm/test_drm_wayland_syncobj.py runs the driver's function */
static int nv_rs_gem_vmap_locked(struct nv_rs_gem_object *nv_gem, struct iosys_map *map) {
    assert(sections == 1 && nv_gem->kms_mem);
    if (!nv_gem->kms_mem->pages) return -EOPNOTSUPP;
    map->vaddr = nv_gem->kms_mem->pages;
    return 0;
}
'''
CASES = r'''
static void check(struct nv_rs_gem_object *gem, int pin, int table_error, int vmap) {
    struct iosys_map map = { 0 };
    struct sg_table *sgt;

    assert(nv_rs_gem_pin(&gem->base) == pin);
    sgt = nv_rs_gem_get_sg_table(&gem->base);
    if (table_error) {
        assert(sgt == ERR_PTR(table_error));
    } else {
        assert(sgt == &table);
        assert(table.pages == (gem->kms_mem ? gem->kms_mem->pages : gem->user_pages) && table.count == 2);
    }
    assert(nv_rs_gem_vmap(&gem->base, &map) == vmap);
    assert(!vmap == !!map.vaddr);
    assert(!sections && !gem->nv_dev->gem_lock.held);
}
int main(void) {
    struct page page[2], *pages[2] = { &page[0], &page[1] };
    struct nv_rs_kms_device kms = { 0 };
    struct nv_rs_drm_device nv = { .kms_dev = &kms };
    struct drm_device dev = { 0 };
    struct nv_rs_kms_memory sys = { .pages = pages, .page_count = 2 }, bare = { 0 }, vid = { .is_vidmem = true };
    struct nv_rs_gem_object sysmem = { { &dev }, NV_RS_GEM_NVKMS, &nv, &sys };
    struct nv_rs_gem_object unbacked = { { &dev }, NV_RS_GEM_NVKMS, &nv, &bare };
    struct nv_rs_gem_object vidmem = { { &dev }, NV_RS_GEM_NVKMS, &nv, &vid };
    struct nv_rs_gem_object user = { { &dev }, NV_RS_GEM_USERMEMORY, &nv, NULL, pages, 2 };

    check(&sysmem, 0, 0, 0);
    check(&unbacked, -EOPNOTSUPP, -EINVAL, -EOPNOTSUPP);
    check(&vidmem, -EOPNOTSUPP, -EOPNOTSUPP, -EOPNOTSUPP);
    check(&user, 0, 0, -EINVAL);

    /* The removal has cleared the device: before its walk reaches an object, the object still holds its memory. */
    nv.kms_dev = NULL;
    check(&sysmem, 0, 0, 0);
    check(&unbacked, -ENODEV, -ENODEV, -ENODEV);
    check(&vidmem, -ENODEV, -ENODEV, -ENODEV);

    /* The walk keeps system memory with pages (disowned) and frees the rest. */
    unbacked.kms_mem = NULL;
    vidmem.kms_mem = NULL;
    check(&sysmem, 0, 0, 0);
    check(&unbacked, -ENODEV, -ENODEV, -ENODEV);
    check(&vidmem, -ENODEV, -ENODEV, -ENODEV);
    check(&user, 0, 0, -EINVAL);
}
'''


class PrimeAfterRemovalTests(unittest.TestCase):
    def test_system_memory_outlives_the_device(self):
        source = DRIVER.read_text()
        functions = [extract_function(source, signature) for signature in (
            "static struct nv_rs_kms_memory *nv_rs_gem_enter_memory(",
            "static int nv_rs_gem_pin(",
            "static struct sg_table *nv_rs_gem_get_sg_table(",
            "static int nv_rs_gem_vmap(",
        )]
        with tempfile.TemporaryDirectory() as directory:
            probe = Path(directory) / "probe"
            subprocess.run([*cc_cmd(), "-std=c11", "-Wall", "-Werror", "-x", "c", "-", "-o", str(probe)],
                           input="\n".join((MOCK, *functions, CASES)), text=True, check=True)
            run_probe(probe, "drm_prime_after_removal", cwd=directory)


if __name__ == "__main__":
    unittest.main()
