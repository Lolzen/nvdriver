use super::*;

#[test]
fn profiles_are_ordered_and_selectable() {
    assert!(!PROFILES.is_empty());
    for pair in PROFILES.windows(2) {
        assert!(
            pair[0].version < pair[1].version || pair[0].version.len() < pair[1].version.len(),
            "{} before {}",
            pair[0].version,
            pair[1].version
        );
    }
    assert_eq!(request(b"580"), Request::R580);
    assert_eq!(request(b""), Request::R580);
    assert_eq!(request(b"auto\n"), Request::Auto);
    assert_eq!(request(b"615.71.09"), Request::Profile(0));
    assert_eq!(request(b"615"), Request::Profile(0));
    assert_eq!(request(b"61"), Request::Unknown);
    assert_eq!(request(b"999.1.2"), Request::Unknown);
    set_thread_override(Some(None));
    assert!(active().is_none());
    set_thread_override(Some(Some(PROFILES[0])));
    assert_eq!(active().map(|p| p.version), Some("615.71.09"));
    set_thread_override(None);
}

#[test]
fn every_profile_is_consistent() {
    for p in PROFILES {
        assert_eq!(&p.version_z[..p.version.len()], p.version.as_bytes());
        assert_eq!(p.version_z.last(), Some(&0));
        assert_eq!(p.identity.driver_version, p.version.as_bytes());
        assert!(p.firmware.gsp_ga10x.ends_with(b"/gsp_ga10x.bin\0"));
        assert!(p.firmware.ucodes_ga10x.ends_with(b"/ucodes_ga10x.bin\0"));
        // the tables are sorted by (class, id) and the resource list names each class once
        for pair in p.tables.methods.windows(2) {
            assert!((pair[0].class, pair[0].id) < (pair[1].class, pair[1].id));
        }
        for (i, r) in p.tables.resources.iter().enumerate() {
            assert!(p.tables.resources[..i].iter().all(|q| q.class != r.class));
        }
        let l = &p.layout;
        assert!(l.rm.channel_alloc.user_end <= l.rm.channel_alloc.bytes);
        assert!(l.rm.gr_get_info_v2_route < l.rm.gr_get_info_v2_bytes);
        assert!(l.queue.element_size_min <= l.queue.element_size_max);
        assert!(!p.class_db.is_empty());
        assert!(p.uvm.routes.iter().all(|r| r.status + 4 <= r.size));
    }
}
