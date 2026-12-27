"""File photos: the right topic, no repeats on a page, and every picture and credit really there."""
from types import SimpleNamespace as Story

import pytest

from app.web.photos import OTHER, PHOTOS, photo_for, photos_for
from app.web.routes_public import STATIC_DIR, templates


def story(slug, summary="", category="KERALA"):
    return Story(slug=slug, english_summary=summary, category=category)


@pytest.mark.parametrize("slug,summary,key", [
    ("keralam-sanctions-59-75-crore-to-supply-25-000-tonnes-of-rice", "The Kerala government has sanctioned Rs 59.75 crore.", "farm"),
    ("four-tamil-nadu-youths-drown-in-bhavani-river", "Four youths drowned, according to police reports.", "river"),
    ("revocation-of-keralam-adgp-ajith-kumar-s-suspension", "Dissent within the ruling Congress party.", "police"),
    ("artists-get-support-reports-say", "", "kerala"),  # "reports" and "support" are not ports
])
def test_photo_matches_the_topic(slug, summary, key):
    assert photo_for(story(slug, summary)).key == key


def test_only_kerala_stories_get_photos_and_none_repeats():
    first, second, delhi = story("cpm-wins-election"), story("bjp-loses-election"), story("court-in-delhi", category="NATIONAL")
    assert list(photos_for([first, second, delhi])) == [first.slug]


def test_every_photo_has_its_files_and_licence():
    for p in [*PHOTOS, OTHER]:
        assert (STATIC_DIR / "img/photos" / f"{p.key}.jpg").is_file() and (STATIC_DIR / "img/photos" / f"{p.key}-s.webp").is_file()
        assert p.author and p.licence_url.startswith("https://creativecommons.org/")


def test_headline_words_are_wrapped_and_escaped():
    assert templates.env.filters["words"]("بھارت <b>") == '<span class="w">بھارت</span> <span class="w">&lt;b&gt;</span>'
