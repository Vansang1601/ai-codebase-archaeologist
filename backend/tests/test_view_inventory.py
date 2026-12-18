from app.static_features import build_view_inventory, extract_routes, summarize_read_routes


def test_eight_views_keep_physical_paths_and_exact_handler_ranges():
    templates = (
        "dashboard.html", "classes/index.html", "students/index.html", "rooms.html",
        "schedule.html", "teachers.html", "enrollment.html", "available.html",
    )
    source = "from fastapi import FastAPI\napp = FastAPI()\ndef render(template):\n    return template\n"
    path = "backend/main.py"
    files = {}
    for index, name in enumerate(templates):
        source += f"\n@app.get('/view/{index}')\ndef handler_{index}():\n    return render({name!r})\n"
        files[f"backend/templates/{name}"] = f"<h1>Tra cứu {index}</h1>"
    routes = extract_routes(path, source)
    views = build_view_inventory(files, routes)
    assert len(views) == len(templates) == 8
    for entry in views:
        index = templates.index(entry["path"].removeprefix("backend/templates/"))
        [handler] = entry["handlers"]
        assert handler["route"] == f"/view/{index}"
        assert handler["path"] == path
        assert source.splitlines()[handler["line_start"] - 1] == f"def handler_{index}():"
    purpose, listed, evidence = summarize_read_routes([(path, source), *files.items()], vi=True)
    assert "tra cứu" in purpose.lower() and len(listed) == 8 and evidence == path
    assert summarize_read_routes([(path, source.replace("@app.get", "@app.post"))], vi=True) is None


def test_view_with_ambiguous_or_unlinked_template_remains_readable():
    source = "@app.get('/')\ndef handler():\n    return render_template('index.html')"
    paths = ["backend/templates/index.html", "templates/index.html", "backend/templates/orphan.html"]
    views = build_view_inventory(paths, extract_routes("backend/main.py", source))
    assert {item["path"] for item in views} == set(paths)
    assert all(not item["handlers"] for item in views)
