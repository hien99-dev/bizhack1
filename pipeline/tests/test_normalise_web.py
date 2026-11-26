from __future__ import annotations

import pytest

from bizhack.normalise.web import classify_url, parse_social, site_key, social_handle


def test_skole_hr_schools_get_different_keys() -> None:
    a = site_key("https://os-vuk-karadzic-zg.skole.hr/kontakt")
    b = site_key("http://www.os-ivan-gorana-kovacica-zg.skole.hr/")
    assert a == "os-vuk-karadzic-zg.skole.hr"
    assert b == "os-ivan-gorana-kovacica-zg.skole.hr"
    assert a != b


def test_edu_rs_schools_are_separate_by_psl() -> None:
    assert site_key("https://www.osvukkaradzic.edu.rs/") == "osvukkaradzic.edu.rs"
    assert site_key("https://ossvetisava.edu.rs/kontakt") == "ossvetisava.edu.rs"


@pytest.mark.parametrize(
    ("url", "key"),
    [
        ("https://www.Muzej.HR/dogadjanja/", "muzej.hr"),
        ("muzej.hr", "muzej.hr"),
        ("//www.muzej.hr/x", "muzej.hr"),
        ("https://events.muzej.hr/x?y=1#z", "muzej.hr"),
        ("HTTPS://WWW2.EXAMPLE.CO.RS:8080/a", "example.co.rs"),
        ("https://пример.срб/о-нама", "xn--e1afmkfd.xn--90a3ac"),
        ("http://www.пример.срб", "xn--e1afmkfd.xn--90a3ac"),
        ("https://xn--e1afmkfd.xn--90a3ac/", "xn--e1afmkfd.xn--90a3ac"),
        ("https://ДЕЧЈИ-ЦЕНТАР.срб", "xn----8sbkebq1bzaq1bi8r.xn--90a3ac"),
        ("https://xyz.wixsite.com/mysite", "xyz.wixsite.com"),
        ("https://abc.webnode.rs/", "abc.webnode.rs"),
        ("https://abc.webnode.hr/", "abc.webnode.hr"),
        ("https://x.mozello.com", "x.mozello.com"),
        ("https://abc.blogspot.com/2020/01/x.html", "abc.blogspot.com"),
        ("https://www.vrtic.weebly.com", "vrtic.weebly.com"),
        ("https://klub.wordpress.com/", "klub.wordpress.com"),
        ("https://igraonica.business.site/", "igraonica.business.site"),
        ("https://user.github.io/x", "user.github.io"),
        ("https://mzo.gov.hr/x", "mzo.gov.hr"),
        ("https://sites.google.com/view/osvuk/home", "sites.google.com/view/osvuk"),
        ("https://sites.google.com/site/OsVuk/kontakt", "sites.google.com/site/osvuk"),
        ("https://sites.google.com/a/skola.rs/osvuk/x", "sites.google.com/a/skola.rs/osvuk"),
        ("http://192.168.1.10/x", "192.168.1.10"),
    ],
)
def test_site_key(url: str, key: str) -> None:
    assert site_key(url) == key


def test_two_google_sites_differ() -> None:
    assert site_key("https://sites.google.com/view/osa") != site_key("https://sites.google.com/view/osb")


@pytest.mark.parametrize(
    "url",
    [
        "https://www.facebook.com/osvuk",
        "https://instagram.com/osvuk",
        "https://linktr.ee/osvuk",
        "https://twitter.com/osvuk",
        "mailto:info@osvuk.hr",
        "tel:+38514567890",
        "javascript:void(0)",
        "ftp://example.com",
        "http://localhost:8000/",
        "",
        "not a url",
    ],
)
def test_site_key_none_for_non_websites(url: str) -> None:
    assert site_key(url) is None


@pytest.mark.parametrize(
    ("url", "kind"),
    [
        ("https://www.osvuk.edu.rs", "website"),
        ("https://os-vuk.skole.hr", "website"),
        ("https://www.facebook.com/osvuk", "facebook"),
        ("https://m.facebook.com/osvuk", "facebook"),
        ("https://hr-hr.facebook.com/osvuk", "facebook"),
        ("https://fb.me/osvuk", "facebook"),
        ("https://www.instagram.com/osvuk/", "instagram"),
        ("https://www.tiktok.com/@osvuk", "tiktok"),
        ("https://www.youtube.com/@osvuk", "youtube"),
        ("https://youtu.be/abc", "youtube"),
        ("https://rs.linkedin.com/company/x", "linkedin"),
        ("https://linktr.ee/osvuk", "linktree"),
        ("https://twitter.com/osvuk", "other"),
        ("https://x.com/osvuk", "other"),
        ("https://maps.google.com/?q=x", "other"),
        ("https://www.google.com/maps/place/x", "other"),
        ("https://www.tripadvisor.co.uk/x", "other"),
        ("mailto:info@osvuk.hr", "other"),
        ("", "other"),
    ],
)
def test_classify_url(url: str, kind: str) -> None:
    assert classify_url(url) == kind


@pytest.mark.parametrize(
    ("url", "handle"),
    [
        ("https://www.facebook.com/OSVukKaradzic/", "osvukkaradzic"),
        ("facebook.com/osvuk?ref=page_internal", "osvuk"),
        ("https://m.facebook.com/osvuk/posts/123", "osvuk"),
        ("https://www.facebook.com/#!/osvuk", "osvuk"),
        ("https://www.facebook.com/pg/osvuk/about/", "osvuk"),
        ("https://facebook.com/profile.php?id=100064123456789", "100064123456789"),
        ("https://www.facebook.com/pages/OS-Vuk-Karadzic/123456789012345", "123456789012345"),
        ("https://www.facebook.com/pages/category/School/OS-Vuk-Karadzic-123456789012/", "123456789012"),
        ("https://www.facebook.com/p/OS-Vuk-Karadzic-100064123456789/", "100064123456789"),
        ("https://www.facebook.com/OS-Vuk-Karadzic-Beograd-123456789012345/", "123456789012345"),
        ("https://www.instagram.com/os.vuk_/", "os.vuk_"),
        ("https://instagram.com/OsVuk?igsh=abc", "osvuk"),
        ("https://www.tiktok.com/@OsVuk", "osvuk"),
        ("https://www.tiktok.com/@osvuk/video/123", "osvuk"),
        ("https://www.youtube.com/@OsVuk", "@osvuk"),
        ("https://www.youtube.com/channel/UCabcDEF", "channel/UCabcDEF"),
        ("https://www.youtube.com/user/OsVuk", "user/osvuk"),
        ("https://www.linkedin.com/company/telekom-srbija/", "company/telekom-srbija"),
        ("https://rs.linkedin.com/in/petar-petrovi%C4%87-123/", "in/petar-petrović-123"),
        ("https://linktr.ee/OsVuk", "osvuk"),
    ],
)
def test_social_handle(url: str, handle: str) -> None:
    assert social_handle(url) == handle


@pytest.mark.parametrize(
    "url",
    [
        "https://www.facebook.com/sharer/sharer.php?u=https://x.hr",
        "https://www.facebook.com/plugins/page.php?href=x",
        "https://www.facebook.com/hashtag/djeca",
        "https://www.facebook.com/watch/?v=1",
        "https://www.facebook.com/reel/123",
        "https://www.facebook.com/stories/123",
        "https://www.facebook.com/profile.php",
        "https://www.facebook.com/",
        "https://www.instagram.com/p/Cxyz123/",
        "https://www.instagram.com/reel/Cxyz/",
        "https://www.instagram.com/reels/Cxyz/",
        "https://www.instagram.com/stories/osvuk/123/",
        "https://www.instagram.com/explore/tags/djeca/",
        "https://vm.tiktok.com/ZMabc/",
        "https://www.youtube.com/watch?v=abc",
        "https://youtu.be/abc",
        "https://www.linkedin.com/feed/",
        "https://www.osvuk.edu.rs/",
    ],
)
def test_social_handle_none_for_non_profiles(url: str) -> None:
    assert social_handle(url) is None


def test_groups_and_events_handled_separately() -> None:
    group = parse_social("https://www.facebook.com/groups/roditeljiosvuk/")
    assert group is not None and (group.kind, group.handle) == ("group", "roditeljiosvuk")
    event = parse_social("https://www.facebook.com/events/987654321/")
    assert event is not None and (event.kind, event.handle) == ("event", "987654321")
    assert social_handle("https://www.facebook.com/groups/roditeljiosvuk/") is None
    assert parse_social("https://www.osvuk.edu.rs/") is None
