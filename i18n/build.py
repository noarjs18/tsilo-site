#!/usr/bin/env python3
"""Fabrique les pages traduites de tsilo.fr à partir de la page française.

  index.html          = la source, en français (c'est elle qu'on modifie)
  i18n/langues.json   = la liste des langues
  i18n/xx.json        = les traductions { "texte français": "texte traduit" }

  python3 i18n/build.py            fabrique /en/, /es/… et le sitemap
  python3 i18n/build.py --liste    affiche tous les textes à traduire
  python3 i18n/build.py --apercu D copie le site complet dans le dossier D

Ajouter une langue : une entrée dans langues.json + un fichier xx.json, puis relancer.
S'il manque une traduction, le script s'arrête et dit laquelle.
"""
import html, json, pathlib, re, shutil, sys

ICI = pathlib.Path(__file__).resolve().parent
RACINE = ICI.parent
SITE = "https://tsilo.fr/"
LANGUES = json.loads((ICI / "langues.json").read_text("utf8"))

JETON = re.compile(r"<!--.*?-->|<script\b.*?</script>|<style\b.*?</style>|<svg\b.*?</svg>|<[^>]+>|[^<]+", re.S)
JS = re.compile(r"_\('((?:[^'\\]|\\.)*)'\)")
EN_LIGNE = {"b", "br", "small", "em", "a"}
ATTRS = re.compile(r'(\s(?:aria-label|title)=")([^"]*)(")')
METAS = re.compile(r'(<meta (?:name="description"|property="og:(?:title|description)") content=")([^"]*)(")')
LETTRE = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ€]")


def nom(t):
    m = re.match(r"</?([a-zA-Z0-9]+)", t)
    return m.group(1).lower() if m else ""


def paires(run):
    """Associe chaque balise ouvrante à sa fermante dans la suite."""
    pile, lien = [], {}
    for i, t in enumerate(run):
        if not t.startswith("<") or nom(t) == "br":
            continue
        if t.startswith("</"):
            if pile and nom(run[pile[-1]]) == nom(t):
                o = pile.pop()
                lien[o] = i
                lien[i] = o
        else:
            pile.append(i)
    return lien


def rogner(run):
    """Enlève au bord d'une suite les espaces et les balises qui n'encadrent pas du texte."""
    a, b = 0, len(run)
    while a < b:
        lien = paires(run[a:b])
        n = b - a
        t, z = run[a], run[b - 1]
        if not t.strip() or nom(t) == "br" and t[0] == "<":
            a += 1
        elif not z.strip() or nom(z) == "br" and z[0] == "<":
            b -= 1
        elif t[0] == "<" and lien.get(0) == n - 1:
            a += 1
            b -= 1
        elif t[0] == "<" and 0 not in lien:
            a += 1
        elif z[0] == "<" and n - 1 not in lien:
            b -= 1
        else:
            break
    return a, b


def cle(run):
    s = "".join("<%s%s>" % ("/" if t[1] == "/" else "", nom(t)) if t[0] == "<" else t for t in run)
    return re.sub(r"\s+", " ", s).strip().replace("<br> ", "<br>")


def remettre(texte, run):
    """Remet les vrais attributs (liens, classes) sur les balises de la traduction."""
    ouvrantes = {}
    for t in run:
        if t[0] == "<" and t[1] != "/":
            ouvrantes.setdefault(nom(t), []).append(t)

    def f(m):
        dispo = ouvrantes.get(m.group(1), [])
        return dispo.pop(0) if dispo else m.group(0)

    r = re.sub(r"<(a|b|em|small|span)>", f, texte)
    perdu = [t for n, l in ouvrantes.items() if n != "br" for t in l]
    if perdu:
        raise SystemExit("Balise perdue dans : %s (%s)" % (texte, perdu))
    return r


def js_lire(s):
    return re.sub(r"\\(.)", lambda m: "\n" if m.group(1) == "n" else m.group(1), s)


def traiter(src, tr):
    """Parcourt la page ; tr(texte français) -> texte traduit."""
    debut, corps = src.split("<body>", 1)
    debut = METAS.sub(lambda m: m[1] + html.escape(tr(html.unescape(m[2]))) + m[3], debut)
    debut = re.sub(r"(<title>)(.*?)(</title>)", lambda m: m[1] + tr(m[2]) + m[3], debut)
    out, run, brut = [], [], []

    def vider():
        if not run:
            return
        a, b = rogner(run)
        seg = run[a:b]
        if seg and LETTRE.search("".join(t for t in seg if t[0] != "<")):
            txt = seg[0]
            avant = txt[: len(txt) - len(txt.lstrip())]
            fin = seg[-1]
            apres = fin[len(fin.rstrip()):]
            out.extend(run[:a])
            out.append(avant + remettre(tr(cle(seg)), seg) + apres)
            out.extend(run[b:])
        else:
            out.extend(run)
        run.clear()

    pile = []  # les <span class="pm|pa"> restent dans la phrase
    for t in JETON.findall(corps):
        inline = t[0] != "<" or nom(t) in EN_LIGNE and not t.startswith("<!")
        if nom(t) == "span" and t[0:2] != "<!":
            if t[1] == "/":
                inline = pile.pop() if pile else False
            else:
                pile.append(bool(re.search(r'class="p[ma]"', t)))
                inline = pile[-1]
        t2 = ATTRS.sub(lambda m: m[1] + html.escape(tr(html.unescape(m[2]))) + m[3], t) if t[0] == "<" and not t.startswith(("<script", "<style", "<!")) else t
        if inline:
            if nom(t) == "a" and t[1] != "/" and run and run[-1] == "</a>":
                vider()  # deux liens collés = deux textes séparés
            run.append(t2)
            continue
        vider()
        if t.startswith("<script"):
            t2 = JS.sub(lambda m: "_(" + json.dumps(tr(js_lire(m[1])), ensure_ascii=False).replace("</script", "<\\/script") + ")", t)
        out.append(t2)
    vider()
    return debut + "<body>" + "".join(out)


def lien(de, vers, fichier=""):
    """Adresse relative d'une langue à l'autre."""
    return ("" if de == "fr" else "../") + ("" if vers == "fr" else vers + "/") + fichier or "./"


def bloc(page, marque, contenu):
    page, n = re.subn(r"<!--i18n:%s-->.*?<!--/i18n-->" % marque, lambda m: "<!--i18n:%s-->%s<!--/i18n-->" % (marque, contenu), page, flags=re.S)
    assert n == 1, marque
    return page


GLOBE = '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><circle cx="10" cy="10" r="8"/><path d="M2 10h16M10 2c5 5 5 11 0 16M10 2c-5 5-5 11 0 16"/></svg>'


def donnees(page, code, d):
    """Fiche lue par les moteurs de recherche : qui est Tsilo, ce qu'il vend, à quel prix."""
    adresse = SITE + ("" if code == "fr" else code + "/")
    desc = html.unescape(re.search(r'<meta name="description" content="([^"]*)"', page)[1])

    def offre(nom_fr, prix, **plus):
        return {"@type": "Offer", "name": d.get(nom_fr, nom_fr), "price": prix, "priceCurrency": "EUR", "url": adresse + "#offres", **plus}

    par_mois = {"@type": "UnitPriceSpecification", "price": "24", "priceCurrency": "EUR", "unitCode": "MON"}
    fiche = {"@context": "https://schema.org", "@graph": [
        {"@type": "Organization", "@id": SITE + "#tsilo", "name": "Tsilo AI", "url": SITE, "logo": SITE + "media/icone-180.png",
         "email": "contact.tsiloai@gmail.com", "founder": {"@type": "Person", "name": "Noa Rajaonarison"}},
        {"@type": "WebSite", "name": "Tsilo AI", "url": adresse, "inLanguage": LANGUES[code]["lang"], "publisher": {"@id": SITE + "#tsilo"}},
        {"@type": "Service", "name": "Tsilo AI", "description": desc, "url": adresse, "provider": {"@id": SITE + "#tsilo"},
         "offers": [offre("Pilote 30 jours", "199"), offre("Tsilo Essentiel", "24", priceSpecification=par_mois)]}]}
    return '<script type="application/ld+json">%s</script>' % json.dumps(fiche, ensure_ascii=False).replace("</", "<\\/")


def habiller(page, code, d, fichier=""):
    def items(balise):
        r = []
        for c, l in LANGUES.items():
            cour = ' aria-current="page"' if c == code else ""
            a = '<a href="%s" lang="%s" hreflang="%s"%s>%s</a>' % (lien(code, c, fichier), l["lang"], l["lang"], cour, l["nom"])
            r.append("<li>" + a + "</li>" if balise else a)
        return "".join(r)

    mot = html.escape(d.get("@langue", "Langue"))
    page = bloc(page, "hreflang", "\n" + "\n".join('<link rel="alternate" hreflang="%s" href="%s">' % (l["lang"], SITE + ("" if c == "fr" else c + "/")) for c, l in LANGUES.items()) + '\n<link rel="alternate" hreflang="x-default" href="%s">\n' % SITE)
    page = bloc(page, "select", '\n    <details class="lang l t r" style="--x:289;--y:30"><summary aria-label="%s, %s : %s">%s<span>%s</span></summary><ul>%s</ul></details>' % (LANGUES[code]["court"], mot, LANGUES[code]["nom"], GLOBE, LANGUES[code]["court"], items(True)))
    page = bloc(page, "donnees", donnees(page, code, d))
    page = bloc(page, "foot", '<nav class="langs" aria-label="%s">%s</nav>' % (mot, items(False)))
    if code != "fr":
        page = bloc(page, "note", '<p class="langnote glass">%s</p>' % d["@note"])
        page = bloc(page, "legalnote", '<p class="langnote glass">%s</p>' % d["@legal"])
    return page


def fabriquer(src, code, fichier=""):
    if code == "fr":
        return habiller(src, "fr", {}, fichier)
    l = LANGUES[code]
    d = json.loads((ICI / (code + ".json")).read_text("utf8"))
    manque, vus = [], set()

    def tr(s):
        vus.add(s)
        if s not in d:
            manque.append(s)
            return s
        return d[s]

    p = traiter(src, tr)
    if manque:
        raise SystemExit("Il manque des traductions dans i18n/%s.json :\n- %s" % (code, "\n- ".join(manque)))
    for s in set(d) - vus:
        if s[0] != "@":
            print("  %s : traduction qui ne sert plus : %s" % (code, s[:70]))
    p = p.replace('<html lang="fr" data-loc="fr-FR">', '<html lang="%s" dir="%s" data-loc="%s">' % (l["lang"], l.get("dir", "ltr"), l["loc"]), 1)
    p = p.replace('rel="canonical" href="%s"' % SITE, 'rel="canonical" href="%s%s/"' % (SITE, code)).replace('og:url" content="%s"' % SITE, 'og:url" content="%s%s/"' % (SITE, code))
    p = re.sub(r'<meta name="claude:search"[^>]*>\n', "", p)
    p = p.replace('"media/', '"../media/')
    p = p.replace('"https://boutique.tsilo.fr/', '"https://boutique.tsilo.fr/%s/' % code)
    return habiller(p, code, d, fichier)


def main():
    src = (RACINE / "index.html").read_text("utf8")
    if "--liste" in sys.argv:
        vus = []
        traiter(bloc(bloc(bloc(src, "select", ""), "foot", ""), "hreflang", ""), lambda s: vus.append(s) or s)
        print(json.dumps(list(dict.fromkeys(vus)), ensure_ascii=False, indent=0))
        return
    nu = bloc(bloc(bloc(bloc(src, "select", ""), "foot", ""), "hreflang", ""), "donnees", "")
    apercu = "--apercu" in sys.argv
    sortie = pathlib.Path(sys.argv[-1]) if apercu else RACINE
    if apercu:
        shutil.copytree(RACINE / "media", sortie / "media", dirs_exist_ok=True)
    for c in LANGUES:
        p = fabriquer(nu, c, "index.html" if apercu else "")
        f = sortie / ("index.html" if c == "fr" else c + "/index.html")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(p, "utf8")
    if not apercu:
        u = "".join("<url><loc>%s%s</loc></url>\n" % (SITE, "" if c == "fr" else c + "/") for c in LANGUES)
        (RACINE / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + u + "</urlset>\n", "utf8")
    print("%d langues fabriquées." % len(LANGUES))


if __name__ == "__main__":
    main()
