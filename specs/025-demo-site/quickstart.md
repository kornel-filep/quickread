# Quickstart: Public talk deck at demo.kfilep.me

## Rebuild the page after changing the deck

In the talk folder (`quickread-talk/source`):

    python3 tools/build.py .
    python3 tools/audience.py quickread-talk.html <repo>/demo/index.html

Then `make check` in the repo (runs `tests/test_demo_page.py` and `tofu test`), open a PR and merge: the deploy job
applies `infra/` and uploads the page.

## Validate

1. `curl -sI https://demo.kfilep.me/` returns 200 over HTTPS, `curl -sI http://demo.kfilep.me/` redirects to https.
2. `curl -s https://demo.kfilep.me/ | grep -c 'class="notes"'` prints 0.
3. `aws s3api get-object --bucket <bucket> --key index.html` without credentials, or the bucket's S3 URL, is denied.
4. Browser check on 390x664 and 412x839 (portrait), 750x342 (landscape) and 1440x900: every slide fits, swipe / tap /
   arrow keys move one slide, `#8` opens slide 8, no console errors (the talk folder's Playwright check does this).
