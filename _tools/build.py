"""アニメ語り図書館のビルド
  python3 _tools/build.py
_anime/*.md（記事）と _transcripts/*.md（発言全文）から
  anime/<slug>.html … 記事ページ
  anime.html        … 一覧ページ
を生成します。必要: pip install markdown pyyaml
"""
import html
import unicodedata, json, re, sys
from pathlib import Path
import markdown, yaml

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "_tools"
SITE = "https://cotton-100.github.io"
# チャンネルの分類（一覧ページの絞り込みボタンの並び順）
CATEGORIES = ["布教解説", "アニメ感想", "アニメ発掘", "演出解剖", "イベント・上映会"]
# 分類の意味（一覧ページで、選んだ分類の説明として表示する）
CATEGORY_NOTES = {
    "布教解説": "好きな作品の魅力を、まだ観ていない人に向けて紹介する回",
    "アニメ発掘": "あまり知られていない作品や、昔の作品を掘り起こす回",
    "アニメ感想": "最後まで観終えた作品や、観直した作品の感想を語る回",
    "演出解剖": "映像演出に注目して、「なぜこの撮り方なのか」を読み解く回",
    "イベント・上映会": "イベントや上映会に参加した感想を語る回",
}
# 検索結果のタイトル（<title>）の先頭に付けて「何が読める記事か」を伝える言葉。
# 記事ごとに変えたいときは front matter の seo_title で丸ごと指定できる
TITLE_KINDS = {
    "布教解説": "魅力解説",
    "アニメ感想": "感想",
    "アニメ発掘": "解説・感想",
    "演出解剖": "演出解説",
    "イベント・上映会": "参加レポート",
}
# ネタバレの程度（一覧ページではこの短い表記だけを出し、具体的な範囲は記事内で開いたときだけ見せる）
SPOILER_LEVELS = {
    "なし": "なし",
    "序盤": "序盤の設定・展開まで",
    "一部": "いくつかの場面に触れます（核心は伏せています）",
    "終盤": "終盤の展開に一部触れます",
    "重大": "物語の重大な展開を含みます",
    "結末": "最終話までの重大な展開を含みます",
}

HEAD_COMMON = """<link rel="icon" href="/favicon.ico">
<link rel="icon" type="image/png" sizes="32x32" href="/favicon-32.png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<!-- Webフォントは描画を待たせない（先に端末の文字で表示し、読み込めたら切り替える） -->
<link rel="preload" as="style" href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,500;0,600;1,500;1,600&family=Shippori+Mincho+B1:wght@500;700;800&family=Zen+Kaku+Gothic+New:wght@400;500;700&display=swap" onload="this.onload=null;this.rel='stylesheet'">
<noscript><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,500;0,600;1,500;1,600&family=Shippori+Mincho+B1:wght@500;700;800&family=Zen+Kaku+Gothic+New:wght@400;500;700&display=swap"></noscript>
<!--LIBRARY_CSS-->
<!-- Cloudflare Web Analytics --><script type='module' src='https://static.cloudflareinsights.com/beacon.min.js' data-cf-beacon='{"token": "f93d402fb88e479886d8bf2eb23a222b"}'></script><!-- End Cloudflare Web Analytics -->"""
# 記事・一覧のCSSは外部ファイルを読みに行かず、ページに直接埋め込む（読み込み1往復ぶん表示が早くなる。LCP対策）
# 編集するのは anime/library.css。build.py を実行すると全ページに反映される
HEAD_COMMON = HEAD_COMMON.replace("<!--LIBRARY_CSS-->",
    "<style>" + (ROOT / "anime" / "library.css").read_text(encoding="utf-8").strip() + "</style>")

def header(current):
    cur = ' aria-current="page"' if current == "library" else ""
    return f"""<div class="lib-top"><div class="inner">
  <div class="brand"><a class="logo" href="/"><picture><source srcset="/logo.webp" type="image/webp"><img src="/logo.png" alt="幕張ことは" width="640" height="220"></picture></a><a class="lib-name" href="/anime.html"{cur}>アニメ語り<br>図書館</a></div>
  <nav aria-label="サイト内メニュー"><a href="/">ホーム</a><a class="nav-lib" href="/anime.html"{cur}><span class="lg">アニメ語り</span>アーカイブ</a><a href="/quiz.html"><span class="lg">幕張ことは杯</span><span class="sm">クイズ</span></a><a href="https://www.youtube.com/@cotton-100" target="_blank" rel="noopener">YouTube</a></nav>
</div></div>"""

FOOTER = """<footer class="lib-foot">
  <picture><source srcset="/logo.webp" type="image/webp"><img class="mark" src="/logo.png" alt="幕張ことは ロゴ" width="640" height="220" loading="lazy"></picture>
  <div class="name">幕張ことは &nbsp;/&nbsp; MAKUHARI KOTOHA</div>
  <div class="links"><a href="/">公式サイト</a><a href="/anime.html">アニメ語りアーカイブ</a><a href="/quiz.html">幕張ことは杯</a><a href="https://www.youtube.com/@cotton-100" target="_blank" rel="noopener">YouTube</a><a href="https://x.com/cotton_makuhari" target="_blank" rel="noopener">X</a></div>
  <p class="note">記事は配信での幕張ことはの発言をもとに構成しています。作品の権利は各権利者に帰属します。</p>
  <div class="copy">© COTTON-100 &nbsp;ALL RIGHTS RESERVED</div>
</footer>"""

def fmt(sec):
    sec = int(sec)
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"

def fill(tpl, **kw):
    for k, v in kw.items():
        tpl = tpl.replace("{{" + k + "}}", str(v))
    left = re.findall(r"\{\{\w+\}\}", tpl)
    assert not left, f"テンプレートの埋め忘れ: {left}"
    return tpl

def load(md_path):
    _, fm, body = md_path.read_text(encoding="utf-8").split("---", 2)
    meta = yaml.safe_load(fm)
    meta["streamed"] = str(meta["streamed"])
    # 配信日（streamed）と記事の公開日（published）・更新日（updated）は分けて持つ
    meta["published"] = str(meta.get("published") or meta["streamed"])
    meta["updated"] = str(meta.get("updated") or meta["published"])
    meta["_body"] = body.strip()
    meta["_url"] = f"{SITE}/anime/{meta['slug']}.html"
    return meta

def link_names(meta):
    return [n for n in (meta.get("link_names") or [meta["work"]]) if n]

def mentions(a, b):
    """記事 a の本文か発言全文に、記事 b の作品名（link_names）が出てくるか"""
    if "_text" not in a:
        tr = ROOT / "_transcripts" / f"{a['slug']}.md"
        a["_text"] = a["_body"] + (tr.read_text(encoding="utf-8") if tr.exists() else "")
    return any(n in a["_text"] for n in link_names(b))

def autolink(body_html, meta, all_meta):
    """本文で他の記事の作品名が最初に出てきたところを、その記事へのリンクにする（見出し・既存リンクの中は除く）"""
    parts = re.split(r"(<[^>]+>)", body_html)
    done, skip = set(), 0
    for i, part in enumerate(parts):
        if part.startswith("<"):
            if re.match(r"<(a|h[1-6])[\s>]", part):
                skip += 1
            elif re.match(r"</(a|h[1-6])>", part):
                skip -= 1
            continue
        if skip:
            continue
        for o in all_meta:
            if o is meta or o["slug"] in done or o.get("status") == "draft":
                continue
            for n in sorted(link_names(o), key=len, reverse=True):
                k = part.find(html.escape(n, quote=False))
                if k != -1:
                    e = html.escape(n, quote=False)
                    part = part[:k] + f'<a class="xref" href="/anime/{o["slug"]}.html">{e}</a>' + part[k + len(e):]
                    done.add(o["slug"])
                    break
        parts[i] = part
    return "".join(parts)

# 記事ページの閲覧数（_tools/fetch_views.py が Cloudflare Web Analytics から集計して保存する。無ければ表示しない）
VIEWS_FILE = ROOT / "_data" / "views.json"
VIEWS = json.loads(VIEWS_FILE.read_text(encoding="utf-8")) if VIEWS_FILE.exists() else {}

def views_html(slug):
    v = VIEWS.get("pages", {}).get(f"/anime/{slug}")
    if v is None:
        return ""
    at = VIEWS.get("through", "").replace("-", ".")
    return f'<span class="views" title="{at}までのこのページの閲覧数（Cloudflareの計測による推計値）">閲覧 約{v:,}</span>'

def jst(date):
    """構造化データの日時（Googleはタイムゾーン付きを推奨）。時刻は持っていないので日本時間の0時とする"""
    return f"{date}T00:00:00+09:00"

def seo_title(meta):
    if meta.get("seo_title"):
        return meta["seo_title"]
    title = meta["title"]
    if not any(n in title for n in link_names(meta) + [meta["work"]]):
        title = f"『{meta['work']}』{title}"   # 見出しに作品名がない記事は、検索用に作品名を足す
    kind = TITLE_KINDS.get(meta.get("category"))
    return f"【{kind}】{title}" if kind else title

def render_article(meta, all_meta):
    vid, body = meta["video_id"], meta["_body"]

    highlights = []
    if "<!-- highlights -->" in body:
        body, hl = body.split("<!-- highlights -->", 1)
        highlights = [l[2:].strip() for l in hl.strip().splitlines() if l.startswith("- ")]

    chapters = []
    spoiler_at = body.find('class="spoiler-note"')
    def heading(m):
        t = int(m.group(3))
        after = spoiler_at != -1 and m.start() > spoiler_at
        chapters.append((len(m.group(1)), m.group(2).strip(), t, after))
        return f"{m.group(1)} {m.group(2).strip()} {{#t{t}}}"
    body = re.sub(r"^(#{2,3}) (.+?) <!-- t=(\d+) -->\s*$", heading, body, flags=re.M)
    body_html = markdown.markdown(body, extensions=["attr_list", "extra"])
    body_html = autolink(body_html, meta, all_meta)

    def add_btn(m):
        tag, attrs, inner = m.groups()
        t = re.search(r'id="t(\d+)"', attrs)
        if not t:
            return m.group(0)
        t = t.group(1)
        return (f'<{tag} id="t{t}">{inner}<a class="jump" href="https://www.youtube.com/watch?v={vid}&amp;t={t}s" '
                f'data-t="{t}">▶ {fmt(t)}</a></{tag}>')
    body_html = re.sub(r"<(h[23])([^>]*)>(.*?)</\1>", add_btn, body_html)

    toc_items, marked = [], False
    for lv, tx, t, after in chapters:
        if after and not marked:
            toc_items.append('<li class="toc-spoiler">ここから先は結末に触れています</li>')
            marked = True
        toc_items.append(f'<li class="lv{lv}"><a href="#t{t}"><span class="tc">{fmt(t)}</span>{html.escape(tx)}</a></li>')
    toc = "\n".join(toc_items)
    # 1時間を超える見出しがあるときは時刻の欄を広げ、全行の時刻と見出しの頭をそろえる
    toc_class = "toc long" if any(t >= 3600 for _, _, t, _ in chapters) else "toc"

    transcript_html = ""
    tr_path = ROOT / "_transcripts" / f"{meta['slug']}.md"
    if tr_path.exists():
        tr = tr_path.read_text(encoding="utf-8")
        tr = re.sub(r'<p class="ts"><a href="#" data-t="(\d+)">[^<]*</a></p>',
                    lambda m: f'<p class="ts"><a href="https://www.youtube.com/watch?v={vid}&amp;t={m.group(1)}s" data-t="{m.group(1)}">{fmt(m.group(1))}</a></p>', tr)
        tr = re.sub(r"（コメント：(.+?)）", r'<span class="cmt">\1</span>', tr)
        tr = re.sub(r"〔注：(.+?)〕", r'<span class="fix">\1</span>', tr)
        transcript_html = markdown.markdown(tr)

    # 関連：本文・発言全文で触れた作品（相手の記事から触れられている場合も含む）を先に、次にタグが重なる記事
    # 下書き（status: draft）の記事は、関連記事にも出さない
    others = [o for o in all_meta if o is not meta and o.get("status") != "draft"]
    mentioned = [o for o in others if mentions(meta, o) or mentions(o, meta)]
    mine = set(meta.get("tags", []))
    by_tag = sorted((o for o in others if o not in mentioned and mine & set(o.get("tags", []))),
                    key=lambda o: (-len(mine & set(o.get("tags", []))), o["slug"]))
    if not mentioned and not by_tag:
        by_tag = [o for o in others if o.get("category") == meta.get("category")]
    def li(o, why):
        return (f'<li><a href="/anime/{o["slug"]}.html">{html.escape(o["title"])}</a>'
                f'<span class="why">{why}</span></li>')
    items = [li(o, "この語りの中で触れた作品" if mentions(meta, o) else "この作品に触れている語り") for o in mentioned][:5]
    items += [li(o, "＃" + "・＃".join(t for t in o.get("tags", []) if t in mine)) if mine & set(o.get("tags", []))
              else li(o, html.escape(o.get("category", ""))) for o in by_tag][:max(0, 6 - len(items))]
    related = ('<ul class="links">' + "".join(items) + "</ul>") if items else '<p class="soon">同じテーマの記事は準備中です。</p>'

    start, end = meta["segment"]
    clips = sorted(((lv, tx, t) for lv, tx, t, _ in chapters), key=lambda c: c[2])
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "Article", "headline": meta["title"], "description": meta["description"],
         "datePublished": jst(meta["published"]), "dateModified": jst(meta["updated"]), "inLanguage": "ja", "mainEntityOfPage": meta["_url"],
         "image": f"https://i.ytimg.com/vi/{vid}/maxresdefault.jpg",
         "author": {"@type": "Person", "name": "幕張ことは", "url": SITE + "/"},
         "isPartOf": {"@type": "CollectionPage", "name": "アニメ語り図書館（アニメ語りアーカイブ）", "url": SITE + "/anime.html"},
         "about": {"@type": "CreativeWork", "name": meta["work"]},
         "video": {"@id": meta["_url"] + "#video"}},
        {"@type": "VideoObject", "@id": meta["_url"] + "#video", "name": meta["stream_title"],
         "description": meta["description"], "uploadDate": jst(meta["streamed"]),
         "thumbnailUrl": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
         "embedUrl": f"https://www.youtube.com/embed/{vid}", "contentUrl": f"https://www.youtube.com/watch?v={vid}",
         "hasPart": [{"@type": "Clip", "name": tx, "startOffset": t,
                      "endOffset": clips[i + 1][2] if i + 1 < len(clips) else end,
                      "url": f"https://www.youtube.com/watch?v={vid}&t={t}s"} for i, (lv, tx, t) in enumerate(clips)]},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "幕張ことは 公式サイト", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": "アニメ語りアーカイブ", "item": SITE + "/anime.html"},
            {"@type": "ListItem", "position": 3, "name": meta["work"], "item": meta["_url"]}]},
    ]}

    return fill((TOOLS / "article.html").read_text(encoding="utf-8"),
        robots='<meta name="robots" content="noindex">' if meta.get("status") == "draft" else "",
        title=html.escape(meta["title"]), seo_title=html.escape(seo_title(meta)), subtitle=html.escape(meta.get("subtitle", "")),
        description=html.escape(meta["description"]), url=meta["_url"], work=html.escape(meta["work"]),
        category=html.escape(meta.get("category", "")), work_info=html.escape(meta.get("work_info", "")),
        spoiler=spoiler_html(meta), streamed=meta["streamed"].replace("-", "."),
        published=meta["published"].replace("-", "."), views=views_html(meta["slug"]),
        note=(f'<dt>補足</dt><dd>{html.escape(meta["note"])}</dd>' if meta.get("note") else ""),
        stream_title=html.escape(meta["stream_title"]), video_id=vid, start=start, toc=toc, toc_class=toc_class, body=body_html,
        highlights="\n".join(f"<li>{html.escape(h)}</li>" for h in highlights),
        tags="".join(f"<li>#{html.escape(t)}</li>" for t in meta.get("tags", [])),
        related=related, transcript=transcript_html,
        jsonld=json.dumps(ld, ensure_ascii=False, indent=1),
        head_common=HEAD_COMMON, header=header("article"), footer=FOOTER)

def spoiler_label(meta):
    return SPOILER_LEVELS[meta.get("spoiler_level", "なし")]

def spoiler_html(meta):
    """記事ページ：程度だけを見せ、具体的な範囲は開いた人だけが読めるようにする"""
    label = f'<span class="spoiler">{html.escape(spoiler_label(meta))}</span>'
    detail = meta.get("spoiler")
    if not detail:
        return label
    return (f'{label}<details class="spoiler-detail"><summary>詳しい範囲を見る（ネタバレを含みます）</summary>'
            f'<p>{html.escape(detail)}</p></details>')

def search_norm(text):
    """一覧の検索用：全角・半角、大文字・小文字、カタカナ・ひらがなの違いをそろえる（library.html の norm() と同じ処理）"""
    t = unicodedata.normalize("NFKC", text).lower()
    return "".join(chr(ord(c) - 0x60) if "\u30a1" <= c <= "\u30f6" else c for c in t)

def render_library(all_meta):
    # 下書き（status: draft）の記事は一覧に載せない（記事ページだけ作り、URLを知っている人が確認できる）
    all_meta = [m for m in all_meta if m.get("status") != "draft"]
    books = []
    for m in sorted(all_meta, key=lambda m: m["streamed"], reverse=True):
        # 検索対象：作品名・略称（link_names と、検索専用の search_aliases）・タイトル・タグなど
        words = " ".join([m["work"], " ".join(link_names(m)), " ".join(m.get("search_aliases", [])), m["title"],
                          m.get("seo_title", ""), m.get("subtitle", ""), m.get("work_info", ""), " ".join(m.get("tags", []))])
        books.append(f"""<li class="book" data-cat="{html.escape(m.get('category', ''))}" data-streamed="{m['streamed']}" data-published="{m['published']}" data-words="{html.escape(search_norm(words))}"><a href="/anime/{m['slug']}.html">
  <div class="thumb" style="background-image:url('https://i.ytimg.com/vi/{m['video_id']}/hqdefault.jpg')" role="img" aria-label="{html.escape(m['stream_title'])}"></div>
  <div class="meta">
    <div class="row"><span class="cat">{html.escape(m.get('category', ''))}</span><span>配信 {m['streamed'].replace('-', '.')}</span><span>記事化 {m['published'].replace('-', '.')}</span>{views_html(m['slug'])}</div>
    <h3>{html.escape(m['work'])}</h3>
    <p>{html.escape(m.get('subtitle', ''))}</p>
    <p class="book-spoiler"><span class="spoiler">ネタバレ：{html.escape(spoiler_label(m))}</span></p>
    <div class="tags">{' '.join('#' + html.escape(t) for t in m.get('tags', [])[:4])}</div>
  </div>
</a></li>""")
    used = {m.get("category") for m in all_meta}
    filters = ['<button type="button" aria-pressed="true" data-cat="">すべて</button>'] + [
        f'<button type="button" aria-pressed="false" data-cat="{c}" data-note="{html.escape(CATEGORY_NOTES[c])}" title="{html.escape(CATEGORY_NOTES[c])}"{"" if c in used else " disabled"}>{c}</button>' for c in CATEGORIES]
    ld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": "アニメ語り図書館（アニメ語りアーカイブ）",
          "url": SITE + "/anime.html", "inLanguage": "ja",
          "author": {"@type": "Person", "name": "幕張ことは", "url": SITE + "/"},
          "mainEntity": {"@type": "ItemList", "itemListElement": [
              {"@type": "ListItem", "position": i + 1, "url": m["_url"], "name": m["title"]}
              for i, m in enumerate(sorted(all_meta, key=lambda m: m["streamed"], reverse=True))]}}
    return fill((TOOLS / "library.html").read_text(encoding="utf-8"),
        count=len(all_meta), books="\n".join(books), filters="\n".join(filters),
        jsonld=json.dumps(ld, ensure_ascii=False, indent=1),
        head_common=HEAD_COMMON, header=header("library"), footer=FOOTER)

REQUIRED = ["title", "slug", "work", "video_id", "stream_title", "streamed", "segment", "category", "description"]

def validate(all_meta, paths):
    """記事を増やすときの事故（上書き・秒数の範囲外・書き忘れ）を生成前に止める"""
    errors, seen = [], {}
    for m, p in zip(all_meta, paths):
        name = p.name
        for k in REQUIRED:
            if not m.get(k):
                errors.append(f"{name}: {k} がありません")
        slug = m.get("slug", "")
        if slug != p.stem:
            errors.append(f"{name}: slug「{slug}」がファイル名と違います（{p.stem}.md にそろえてください）")
        if slug in seen:
            errors.append(f"{name}: slug「{slug}」が {seen[slug]} と重複しています（別の記事を上書きしてしまいます）")
        seen[slug] = name
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", str(m.get("video_id", ""))):
            errors.append(f"{name}: video_id「{m.get('video_id')}」がYouTubeの動画IDの形ではありません")
        for k in ("streamed", "published", "updated"):
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", m[k]):
                errors.append(f"{name}: {k}「{m[k]}」は YYYY-MM-DD で書いてください")
        if m["published"] < m["streamed"]:
            errors.append(f"{name}: published（記事化日）が streamed（配信日）より前になっています")
        if m.get("category") and m["category"] not in CATEGORIES:
            errors.append(f"{name}: category「{m['category']}」は分類一覧（{'、'.join(CATEGORIES)}）にありません")
        if m.get("spoiler_level", "なし") not in SPOILER_LEVELS:
            errors.append(f"{name}: spoiler_level「{m.get('spoiler_level')}」は {'／'.join(SPOILER_LEVELS)} のどれかにしてください")
        if m.get("spoiler") and "spoiler_level" not in m:
            errors.append(f"{name}: spoiler（詳しい範囲）があるのに spoiler_level（一覧に出す程度）がありません")
        seg = m.get("segment") or [0, 0]
        if len(seg) != 2 or not seg[0] < seg[1]:
            errors.append(f"{name}: segment は [開始秒, 終了秒] で、開始 < 終了にしてください")
            continue
        for t in re.findall(r"<!-- t=(\d+) -->", m["_body"]):
            if not seg[0] <= int(t) <= seg[1]:
                errors.append(f"{name}: 見出しの t={t}（{fmt(t)}）が配信の対象範囲 {fmt(seg[0])}〜{fmt(seg[1])} の外です")
        tr = ROOT / "_transcripts" / f"{slug}.md"
        if not tr.exists():
            errors.append(f"{name}: 発言全文 _transcripts/{slug}.md がありません")
        else:
            for t in re.findall(r'data-t="(\d+)"', tr.read_text(encoding="utf-8")):
                if not seg[0] - 60 <= int(t) <= seg[1] + 60:
                    errors.append(f"_transcripts/{slug}.md: 時刻 {fmt(t)} が対象範囲の外です")
        if "<!-- highlights -->" not in m["_body"]:
            errors.append(f"{name}: 「ことはの注目ポイント」（<!-- highlights -->）がありません")
    if errors:
        print("入力チェックで止めました：", *errors, sep="\n  - ")
        sys.exit(1)

# サイトマップに載せる、記事以外のページ（記事は _anime から自動で追加。下書きは載せない）
SITEMAP_PAGES = ["/", "/anime.html", "/quiz.html"]

def sitemap_urls(all_meta):
    live = [m for m in all_meta if m.get("status") != "draft"]
    newest = max((m["updated"] for m in live), default=None)
    urls = [(u, newest if u == "/anime.html" else None) for u in SITEMAP_PAGES]
    return urls + [(f"/anime/{m['slug']}.html", m["updated"]) for m in sorted(live, key=lambda m: m["slug"])]

def render_sitemap_txt(all_meta):
    """テキスト形式のサイトマップ（1行1URL）。XML版と同じURLを載せる"""
    return "".join(f"{SITE}{u}\n" for u, _ in sitemap_urls(all_meta))

def render_sitemap(all_meta):
    urls = sitemap_urls(all_meta)
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    lines += [f"  <url><loc>{SITE}{u}</loc>" + (f"<lastmod>{d}</lastmod>" if d else "") + "</url>" for u, d in urls]
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"

def main():
    check = "--check" in sys.argv
    paths = sorted((ROOT / "_anime").glob("*.md"))
    all_meta = [load(p) for p in paths]
    validate(all_meta, paths)
    if check:
        # 公開中のHTMLが、今の記事データから作り直したものと一致するか（再生成し忘れの検出）
        outputs = {ROOT / "anime" / f"{m['slug']}.html": render_article(m, all_meta) for m in all_meta}
        outputs[ROOT / "anime.html"] = render_library(all_meta)
        outputs[ROOT / "sitemap.xml"] = render_sitemap(all_meta)
        outputs[ROOT / "sitemap.txt"] = render_sitemap_txt(all_meta)
        stale = [p for p, v in outputs.items() if not p.exists() or p.read_text(encoding="utf-8") != v]
        known = {p.name for p in outputs}
        orphans = [p for p in (ROOT / "anime").glob("*.html") if p.name not in known]
        for p in stale:
            print("再生成が必要：", p.relative_to(ROOT))
        for p in orphans:
            print("元の記事がないHTML：", p.relative_to(ROOT))
        if stale or orphans:
            print("→ python3 _tools/build.py を実行してからコミットしてください"
                  + ("（元の記事がないHTMLは自動で削除されます）" if orphans else ""))
            sys.exit(1)
        print(f"OK：{len(all_meta)}記事と一覧はすべて最新です")
        return
    (ROOT / "anime").mkdir(exist_ok=True)
    for m in all_meta:
        out = ROOT / "anime" / f"{m['slug']}.html"
        out.write_text(render_article(m, all_meta), encoding="utf-8")
        print(out.relative_to(ROOT), "（下書き：検索除け中）" if m.get("status") == "draft" else "")
    (ROOT / "anime.html").write_text(render_library(all_meta), encoding="utf-8")
    print("anime.html")
    (ROOT / "sitemap.xml").write_text(render_sitemap(all_meta), encoding="utf-8")
    (ROOT / "sitemap.txt").write_text(render_sitemap_txt(all_meta), encoding="utf-8")
    print("sitemap.xml / sitemap.txt")
    # 記事を削除・改名したときに残る、古い記事HTMLを片付ける（anime/ の .html は全部この処理で作ったもの）
    known = {f"{m['slug']}.html" for m in all_meta}
    for old in sorted((ROOT / "anime").glob("*.html")):
        if old.name not in known:
            old.unlink()
            print("削除：", old.relative_to(ROOT), "（元の記事がないため）")

if __name__ == "__main__":
    main()
