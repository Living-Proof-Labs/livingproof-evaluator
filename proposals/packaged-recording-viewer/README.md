<!-- SPDX-License-Identifier: Apache-2.0 -->

# Proposed packaged recording viewer

Status: draft design and reference tests, not an accepted implementation or result
schema extension. Refs [Reports Action #113](https://github.com/Living-Proof-Labs/verification-reports-action/issues/113).
Do not put this object in a released descriptor yet. Existing implementations
still reject unknown properties. This change grants no browser execution authority.

## Why a separate slice

There is no released generic declarative widget that implements the existing
recorded-frame player. Facts rows and links do not provide seeking or playback.
The released Reports Action v4.1.0 requires a separate caller viewer registry
and a stable evaluator declaration. Its fresh composition also compares the
actual result identity, installed version and provenance with that declaration.
Changing a SHA declaration to a tag after evaluation is invalid.

The implementation contract already limits installation to the descriptor's own
repository and exact commit. Preserve that boundary: a proposed optional
`presentation` object would name a self-contained asset **inside that installed
evaluator distribution**, never a URL, another repository, moving tag or result
artifact. `contract.schema.json` describes only that proposed object. It does not
change `schema/implementation.schema.json` or make a result an authority for code.
A downstream implementation must be independently reviewed and released before
this can become an accepted field.

## Proposed data and binding

`kind` selects the generic recording-viewer protocol. `asset.path` is a normalized
package-relative HTML resource, and `asset.sha256` fixes its bytes. No scripts,
styles, imports, network locations, sandbox flags, or executable URLs can be
supplied separately. `recording_format` identifies the supported data document;
`binding` selects the existing details-file digest and exact trial binding.

The independently authenticated selected evaluator release remains the only
consumer selection. It binds repository, stable tag, commit, descriptor bytes,
installed distribution and installed version. Explicitly require the authenticated
release record to say `immutable: true`, stable, and published; a resolved tag and
matching asset hash alone are insufficient. The descriptor and asset MUST be
read from that same verified distribution/source; an evaluator result or restored
report cannot supply either. The installed result identity/provenance must agree
with the selected evaluator. Resolve no extra evaluator version from this object.

Verify package/archive integrity and regular-file containment before reading the
asset; reject symlinks, traversal, duplicate archive paths, absent assets, wrong
hashes and external references. Verify the raw recording bytes before parsing.
The format owner supplies one canonical, versioned parser/validator. Both shared
publishing paths invoke that same implementation; neither publisher interprets
its own copy of the recording layout. In the actual G1 recording, identity is
`trials[n].trial`, with `simulator` and `robot` siblings, not a flat trial index.
The generic publication boundary authenticates the selected result citation and
recording bytes once, then passes them to that validator and binds exactly one
matching
run/configuration/positive-integer trial/observation digest. Reject bool indices,
missing or ambiguous records, malformed or mismatched evidence. No stale player
survives refusal. Preserve the raw Recorded data fallback and all grading values.

## Trust decision remains explicit

Selecting a package for native evaluation does **not** automatically authorize
serving its executable HTML on a report origin. Today's independent viewer-code
approval cannot be replaced by trusting a result's hash or a descriptor alone.
The generic consumer must retain equivalent authenticated, reviewed release-code
authority before serving packaged executable bytes. Specifically, executable
activation remains denied until **independent code approval is authenticated and
bound to the immutable selected release and exact asset digest**. A package
claiming its own hash is not that approval. Both publishers must consume the same
verified approval, without a per-publisher/per-evaluator registry. The approval
representation and verification path require independent design review before
activation. No schema validation result
provides that authority. Until that trust path is independently agreed and
implemented, refuse executable publication; retain data-only output.

Do not change the existing sandbox, content-security policy, origin, redirect or
restoration rules. In particular, a result cannot request `allow-same-origin`,
add permissions or choose its execution origin. If equivalent review/authority
cannot be derived from the selected immutable package under existing policy,
prefer a built-in data-only recording renderer; that is a different implementation
and must not be advertised as the exact existing player.

## Reference proof and limits

Run `task setup`, then `uv run --locked --no-sync pytest tests/test_packaged_viewer_proposal.py`.
The reference tests demonstrate the proposed shape and binding using synthetic
package bytes, independently supplied selection metadata and recording data.
This is one contract vector, not two-publisher integration evidence. It uses
synthetic values with the real nested trial/simulator/robot shape, and calls an
explicit format-owned reference adapter. That adapter is not a complete Health
format validator. Tests do not fetch, install, serve, execute or authorize HTML;
they do not prove publisher parity or a real release. Existing implementation schemas remain unchanged.

## Shared panel layout acceptance

The active evaluator detail uses the full available width and content height below
its tabs, in normal document flow. Reporter owns this generic host layout for both
publishers. No Health-specific layout branch or all-evaluator redesign is proposed.
At 390px and desktop widths, the page is the only scrolling surface: no fixed-height
scrolling evaluator panel or player iframe, and no horizontal overflow. Playback,
seeking and the Recorded data fallback remain reachable. A touch drag on the scrub
control changes the selected sample; a vertical swipe over non-control player/panel
content scrolls the outer document, not a nested document.

A securely isolated player remains acceptable only if it fits without an inner
scrollbar. Keep the current sandbox, CSP and origin restrictions. Do not solve this
by removing isolation or merely hiding overflow and clipping controls. The current
released viewer/host pair has no content-height handshake. An independently reviewed
generic sizing mechanism (including authenticated sender/frame, bounded numeric
height and resize behavior), or a suitable trusted transport, is a separate required
decision. It cannot be replaced by declaring the current fixed-height embed done.

Observed baseline, 2026-11-29: public Action run `46230888758`, released viewer digest
`9c08b355bd6a90f80a79f1d4369282050473db5ae092ae7ddb41ecf46f490995`, recording digest
`94fc25ca9429420f6635c8f54245093c7f4404dafd83eca9693fd9a735272207`.
An unchanged local copy of that public report/player/data was tested in Chromium
with a 390px touch viewport. Scrubbing moved sample 0 to 409, but the iframe's
658px viewport contained 2,617px of content. A vertical swipe moved the inner scroll
position 569 to 1,008 while the page stayed at 1,858. Its sandbox remained
`allow-scripts allow-same-origin`. **Page-only scrolling is not met.** This diagnoses
the existing release; it is not acceptance of this proposal or live manual parity.
At 1280px, the same 658px iframe contained 1,740px of content. Scrubbing moved
sample 0 to 403; a swipe moved inner scroll 0 to 521 while the page stayed at 963.
Desktop therefore also fails the page-only scrolling requirement.

## Delivery after design review

1. Agree the generic package authority and transport in this contract, then have
   the loader and Reporter owners implement it. Reporter owns HTML composition;
   Action only transports the selected evaluator and verified inputs. No
   per-evaluator registry, renderer branch or copied publisher player is added.
2. Health owns building the viewer. Its evaluator distribution can package those
   exact reproducible released bytes, recording their origin during its build;
   publishers do not copy or reconstruct the source. Same evaluator release and
   recording must produce identical player/data bytes in both publishers.
3. Keep exact-commit PR CI. After a Health release, genuinely evaluate the retained
   recording with the release tag returned by the release workflow. Verify actual
   installed version and source commit; never relabel the earlier dev result.
   Manual Latest follows this authenticated release automatically.
4. Prove both real report entry paths and phone seeking, optional omission,
   invalid-data refusal, full manifests, and two successive restores without
   modifying historical bytes or accepting approval asserted by history itself.
   Archived executable bytes remain independently bound to authenticated successful
   deployment history and exact manifests; current release selection is not
   retroactive authorization for archived code.

This does not take over the team's facts work (Action #110 / Reporter #140),
report-site ownership (#75), or advisory-only publication (Reporter #176).
Those are separate from packaging and authenticating replay contributions.
