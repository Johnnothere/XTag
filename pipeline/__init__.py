"""The funnel of understanding — one module per stage.

Stage 1 is collection, which lives in app.py and is not moved here. This
package is stages 2 to 4, the reading layer:

    read.py   stage 2 — read each item in full: type, claims, stance,
                        persuasion techniques, hook, call to action, audience
    gate.py   stage 3 — remove what carries nothing, with a reason per
                        removal and nothing deleted
    group.py  stage 4 — group claims into clusters across languages, and
                        clusters into narratives by frame and purpose

Three rules hold across every module here:

1. **No module imports app.py.** Everything a stage needs from the Flask app
   — the Claude call, the JSON parser, the document fence — arrives as a
   function argument. That keeps the import graph one-way, and it is what
   lets every test in tests/test_pipeline_*.py run offline against fakes
   with no key, no network and no Flask.

2. **Every stage is idempotent and records its provenance.** A stage can be
   re-run over the same inputs and produce the same outputs, and every
   output carries the model and prompt_version that produced it, so a prompt
   change does not silently make old and new readings comparable.

3. **A failure is counted, never hidden.** No stage raises into a request
   handler, and no stage reports a clean result over a partial one: an item
   that could not be read is an item with no reading and a recorded reason,
   and it shows up in the coverage figure.
"""

from . import gate, group, read

__all__ = ["read", "gate", "group"]
