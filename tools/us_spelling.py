#!/usr/bin/env python3
"""US English spelling check for the whole repo. `us_spelling.py` lists British spellings (exit 1 if any);
`us_spelling.py --fix` rewrites them. tools/lint.py runs the check.

Left alone: words joined to an underscore, which are real file names or identifiers (RELION writes
run_it*_optimiser.star and *_optimisation_set.star), recorded data in evals/*/files/, and lines ending in `lint: allow`.
"""
import re, subprocess, sys

# British stem -> US stem; the stem is matched inside a word, so endings (-ed, -ing, -ation ...) follow along.
STEMS = [("behaviour", "behavior"), ("colour", "color"), ("neighbour", "neighbor"), ("favour", "favor"),
         ("honour", "honor"), ("labour", "labor"), ("rigour", "rigor"), ("vapour", "vapor"), ("grey", "gray"),
         ("centred", "centered"), ("centring", "centering"), ("centre", "center"), ("metre", "meter"),
         ("fibre", "fiber"), ("labelled", "labeled"), ("labelling", "labeling"), ("modelled", "modeled"),
         ("modelling", "modeling"), ("cancelled", "canceled"), ("cancelling", "canceling"),
         ("signalling", "signaling"), ("travelled", "traveled"), ("travelling", "traveling"),
         ("catalogue", "catalog"), ("artefact", "artifact"), ("licence", "license"), ("defence", "defense"),
         ("judgement", "judgment"), ("towards", "toward"), ("whilst", "while"), ("amongst", "among"),
         ("learnt", "learned"), ("focuss", "focus"), ("analyse", "analyze"), ("analysing", "analyzing"),
         ("catalyse", "catalyze"), ("sceptic", "skeptic"), ("aluminium", "aluminum")]
ISE = ("optim normal organ recogn summar minim maxim initial character visual standard util priorit parametr symmetr "
       "binar quant local serial final regular discret synchron random token polar harmon categor custom penal stabil "
       "equal linear vector factor memor crystall emphas neutral real special general").split()
WORD = re.compile(r"(?<![A-Za-z_])[A-Za-z]+(?![A-Za-z_])")
IS = re.compile(r"(?i)\b((?:un|re|de|over|under|non)?(?:%s))is(e|ed|es|er|ers|ing|ation|ations)\b" % "|".join(ISE))


def like(old, new):
    return new.upper() if old.isupper() else new.capitalize() if old[0].isupper() else new


def us(word):
    if word == "generalise":                                 # the repo's default branch name
        return word
    m = IS.fullmatch(word)
    if m:
        k = len(m.group(1))                                   # ...is(e) -> ...iz(e)
        return word[:k + 1] + ("Z" if word.isupper() else "z") + word[k + 2:]
    low = word.lower()
    for b, a in STEMS:
        if b in low:
            return like(word, low.replace(b, a))
    return word


def convert(line):
    return line if "lint: allow" in line else WORD.sub(lambda m: us(m.group(0)), line)


def files():
    out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], stdout=subprocess.PIPE, check=True,
                         universal_newlines=True).stdout.split("\n")
    skip = re.compile(r"^evals/[^/]+/files/|^evals/results/|(^|/)LICENSE|us_spelling\.py$")
    return [f for f in out if f and not skip.search(f)]


def check(fix=False):
    hits = []
    for f in files():
        try:
            with open(f, encoding="utf-8", newline="") as fh:
                lines = fh.read().split("\n")
        except (UnicodeDecodeError, FileNotFoundError, IsADirectoryError):
            continue
        new = [convert(x) for x in lines]
        for i, (a, b) in enumerate(zip(lines, new), 1):
            if a != b:
                words = [w for w in WORD.findall(a) if us(w) != w]
                hits.append("%s:%d: %s" % (f, i, ", ".join("%s -> %s" % (w, us(w)) for w in words)))
        if fix and new != lines:
            with open(f, "w", encoding="utf-8", newline="") as fh:
                fh.write("\n".join(new))
    return hits


TESTS = {"summarise": "summarize", "Optimisation": "Optimization", "CENTRED": "CENTERED", "serialises": "serializes",
         "unnormalised": "unnormalized", "neighbouring": "neighboring", "Analyse": "Analyze", "greyscale": "grayscale",
         "optimistic": "optimistic", "otherwise": "otherwise", "promise": "promise", "organism": "organism",
         "minimise": "minimize", "generalise": "generalise", "RANDOMISED": "RANDOMIZED", "centres": "centers"}
for _w, _x in TESTS.items():
    if us(_w) != _x:
        sys.exit("us_spelling.py self-test failed: %s -> %s, expected %s" % (_w, us(_w), _x))

if __name__ == "__main__":
    h = check("--fix" in sys.argv[1:])
    print("\n".join(h[:200]))
    print("%d line(s) %s" % (len(h), "rewritten" if "--fix" in sys.argv[1:] else "with British spelling"))
    sys.exit(0 if "--fix" in sys.argv[1:] or not h else 1)
