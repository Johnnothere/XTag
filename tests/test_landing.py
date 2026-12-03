"""Landing page (templates/landing.html, "Operator", Dec 2026).

Static checks that need no browser: the template renders through Jinja, the hero's
{{ holes }} stay inside its <template> (wrapped in {% raw %}), every in-page link has a
target, the only route it links to is on the public allowlist, the sample case is
labelled as sample data, and nothing confidential reaches the public page."""
import os, re, sys
sys.path.insert(0, ".")
import jinja2

P = F = 0
def chk(n, c, e=""):
    global P, F
    if c: P += 1; print(f"  PASS  {n}" + (f"  [{e}]" if e else ""))
    else: F += 1; print(f"  FAIL  {n}  {e}")

src = open("templates/landing.html", encoding="utf-8").read()
env = jinja2.Environment(loader=jinja2.FileSystemLoader("templates"), autoescape=True)

print("\n=== renders ===")
try:
    out = env.get_template("landing.html").render(); ok = True
except Exception as ex:
    out, ok = "", False; print("   ", ex)
chk("renders through Jinja", ok)
chk("{% raw %} markers are consumed", "{% raw %}" not in out and "{% endraw %}" not in out)
chk("raw block wraps the hero template and script", src.index("{% raw %}") < src.index('<template id="xt-hero-tpl">') < src.index("</script>") < src.index("{% endraw %}"))

print("\n=== hero ===")
t0 = out.find('<template id="xt-hero-tpl">'); t1 = out.find("</template>", t0)
chk("hero template present", t0 > 0 and t1 > t0)
tpl = out[t0:t1]
markup = out[:t0]
chk("no {{ holes }} in the static page", "{{" not in markup)
chk("hero holes survive inside the template", "{{ caption }}" in tpl and "{{ threat }}" in tpl)
script = out[t1:]
chk("binding runtime and hero logic shipped", "const XTBind" in script and "class XTagHero extends DCLogic" in script)
chk("hero mount point present", 'id="xt-hero"' in markup)
chk("no-JS fallback for the hero", "<noscript>" in markup)
chk("replay is labelled as compressed sample data", "replay, time compressed" in tpl and "Sample data" in tpl)
chk("reduced motion respected", "prefers-reduced-motion" in src and "matchMedia('(prefers-reduced-motion: reduce)')" in script)
chk("no external scripts", not re.search(r'<script[^>]+src=', out))

print("\n=== one screen, no player bar ===")
chk("fixed nav with the three section links", 'class="xt-nav"' in markup and all(f'data-nl="{k}"' in markup for k in ("capabilities", "desks", "evidence")))
chk("hero has the Ring, not a player bar", 'class="xt-ring"' in tpl and 'type="range"' not in tpl and "Replay from the start" not in tpl)
chk("Ring is a labelled pause button", 'aria-label="{{ playLabel }}"' in tpl and "Pause the replay" in script)
chk("hero is sized to one viewport", "100svh" in tpl or "100svh" in script)
chk("replay and stage jumps live in the desks section", markup.count("data-seek=") == 5 and "Replay from the start" in markup)
chk("hero listens for replay and seek", "'xt-replay'" in script and "'xt-seek'" in script)
chk("console section scales to fit", "data-fit" in markup and "data-fit-inner" in markup)

print("\n=== links ===")
ids = set(re.findall(r'id="([^"]+)"', out))
anchors = set(re.findall(r'href="#([^"]+)"', out))
missing = sorted(a for a in anchors if a not in ids)
chk("every in-page anchor has a target", not missing, ", ".join(missing))
routes = sorted(set(re.findall(r'href="(/[^"#]*)"', out)))
chk("only links to /request-access", routes == ["/request-access"], ", ".join(routes))
app = open("app.py", encoding="utf-8").read()
allow = re.search(r"_PUBLIC_EXACT_PATHS = \{(.*?)\}", app, re.S).group(1)
chk("/request-access is on the public allowlist", '"/request-access"' in allow)
chk("no link to API routes the public instance 404s", "/api/" not in "".join(re.findall(r'href="([^"]*)"', out)))

print("\n=== content ===")
chk("view buttons for all three console views", all(f'data-tab="{k}"' in markup for k in ("narrative", "graph", "timeline")))
chk("one view visible at load", markup.count("<div data-view=") == 3 and markup.count(" hidden>") >= 2)
for fig in ("t100", "t73", "t70"):
    chk(f"evidence counter {fig}", f"cnt {fig}" in markup)
chk("evidence sources cited", "Red-team harness" in markup and "25M attributed posts" in markup)
chk("sample case labelled in the page", markup.count("sample data") >= 1)
low = out.lower()
for word in ("hezbollah", "reichman", "counter-terrorism", "international institute for counter"):
    chk(f"public page does not mention {word!r}", word not in low)
chk("no tracked-uppercase labels", "text-transform:uppercase" not in out.replace(" ", ""))

print("\n=== request-access page (same design as the landing page) ===")
try:
    ra = env.get_template("request_access.html").render(); ok = True
except Exception as ex:
    ra, ok = "", False; print("   ", ex)
chk("request_access renders through Jinja", ok)
chk("same fixed nav, links back to the landing sections",
    'class="xt-nav"' in ra and all(f'href="/#{k}"' in ra for k in ("capabilities", "desks", "evidence")))
chk("Request access is the current page in the nav", 'class="xt-cta" aria-current="page"' in ra)
chk("same type and palette as the landing page", "family=Geist" in ra and "#0d0e10" in ra and "#efefef" in ra)
chk("old design is gone (serif, cream paper, hash tile)",
    "Instrument" not in ra and "#faf9f5" not in ra and 'class="hash"' not in ra)
chk("same footer as the landing page", 'class="foot"' in ra and "The relevance gate" in ra)
landing_ids = set(re.findall(r'id="([^"]+)"', out))
ra_targets = set(re.findall(r'href="/#([^"]+)"', ra))
chk("every /#section link exists on the landing page", ra_targets <= landing_ids, ", ".join(sorted(ra_targets - landing_ids)))
ra_routes = sorted(set(re.findall(r'href="(/[^"#]*)"', ra)))
chk("links only to / and /request-access", ra_routes == ["/", "/request-access"], ", ".join(ra_routes))
caps = dict(re.findall(r'"(\w+)": (\d+)', re.search(r"_ACCESS_FIELD_MAX = \{(.*?)\}", app, re.S).group(1)))
for k, n in caps.items():
    chk(f"field {k!r} present with the server's length cap ({n})",
        re.search(rf'id="{k}" name="{k}"[^>]*maxlength="{n}"', ra) is not None)
chk("form posts to the public access-request API", "fetch('/api/access-request'" in ra and '"/api/access-request"' in app)
chk("without JS the form POSTs (no personal data in the URL)", 'method="post" action="/api/access-request"' in ra)
chk("confirmation state present", 'id="doneView"' in ra and "Request received." in ra)
chk("reduced motion respected", "prefers-reduced-motion" in ra)
ra_low = ra.lower()
for word in ("hezbollah", "reichman", "counter-terrorism", "international institute for counter"):
    chk(f"request page does not mention {word!r}", word not in ra_low)
chk("no tracked-uppercase labels on the request page", "text-transform:uppercase" not in ra.replace(" ", ""))

print(f"\n{'='*46}\n  {P} passed, {F} failed\n{'='*46}")
sys.exit(1 if F else 0)
