import { useState } from "react";
import type { Article } from "../api/types";
import { Badge, Card, Empty, ErrorNote, Field, Loaded, Notice, PageHeader, Select } from "../components/ui";
import { useApp } from "../lib/context";
import { dateTime, label } from "../lib/format";
import { useAction, useLoad } from "../lib/hooks";
import { canEditArticle, hasRole, splitList } from "../lib/rules";
import { HitList } from "./ReplyPanel";

export function Knowledge({ id }: { id: number | null }) {
  const { api, meta } = useApp();
  const [category, setCategory] = useState("");
  const [status, setStatus] = useState("");
  const [text, setText] = useState("");
  const [query, setQuery] = useState("");
  const [creating, setCreating] = useState(false);
  const list = useLoad(() => api.articles({ category, status }), [api, category, status]);
  const hits = useLoad(() => (query ? api.searchArticles({ q: query, category, limit: 10 }) : Promise.resolve([])), [api, query, category]);
  return (
    <>
      <PageHeader title="Knowledge Base" actions={<button type="button" className="btn btn-primary" onClick={() => { setCreating(true); window.location.hash = "#/knowledge"; }}>New article</button>} />
      <form className="filters" role="search" onSubmit={(e) => { e.preventDefault(); setQuery(text.trim()); }}>
        <Field label="Search published articles">{(f) => <input id={f} type="search" maxLength={500} value={text} onChange={(e) => { setText(e.target.value); if (!e.target.value) setQuery(""); }} />}</Field>
        <button type="submit" className="btn">Search</button>
        <Select label="Category" empty="All" value={category} onChange={setCategory} options={meta.categories} />
        <Select label="Status (browse list)" empty="All" value={status} onChange={setStatus} options={["draft", "published", "archived"]} />
      </form>
      {query && <Card title={`Search results for “${query}”`}><Loaded result={hits} what="results">{(rows) => <HitList hits={rows} />}</Loaded></Card>}
      <div className={`inbox ${id || creating ? "has-detail" : ""}`}>
        <div className="ticket-list">
          <Loaded result={list} what="articles">
            {(rows) => rows.length === 0 ? <Empty>No articles match.</Empty> : (
              <ul>{rows.map((a) => (
                <li key={a.id}><a className={a.id === id ? "ticket active" : "ticket"} href={`#/knowledge/${a.id}`} onClick={() => setCreating(false)}>
                  <strong>{a.title}</strong><span className="row"><Badge value={a.status} /><span className="muted">{label(a.category)}</span></span>
                </a></li>
              ))}</ul>
            )}
          </Loaded>
        </div>
        <div className="ticket-detail">
          {creating ? <Editor article={null} onSaved={(a) => { setCreating(false); void list.reload(); window.location.hash = `#/knowledge/${a.id}`; }} onCancel={() => setCreating(false)} />
            : id ? <ArticleView key={id} id={id} onSaved={() => void list.reload()} /> : <Empty>Select an article to read it.</Empty>}
        </div>
      </div>
    </>
  );
}

function ArticleView({ id, onSaved }: { id: number; onSaved: () => void }) {
  const { api, agent } = useApp();
  const result = useLoad(() => api.article(id), [api, id]);
  const [editing, setEditing] = useState(false);
  return (
    <Loaded result={result} what="article">
      {(a) => editing
        ? <Editor article={a} onSaved={() => { setEditing(false); void result.reload(); onSaved(); }} onCancel={() => setEditing(false)} />
        : (
          <>
            <a className="back" href="#/knowledge">← Back to list</a>
            <Card title={a.title} actions={<button type="button" className="btn" disabled={!canEditArticle(agent, a)} onClick={() => setEditing(true)}>Edit</button>}>
              <div className="row"><Badge value={a.status} /><span className="muted">{label(a.category)} · updated {dateTime(a.updated_at)} · by {a.created_by}</span></div>
              {a.tags.length > 0 && <p className="muted">Tags: {a.tags.join(", ")}</p>}
              <p className="prewrap">{a.body}</p>
              {!canEditArticle(agent, a) && <p className="hint">Editing published or archived articles needs the supervisor role.</p>}
            </Card>
          </>
        )}
    </Loaded>
  );
}

function Editor({ article, onSaved, onCancel }: { article: Article | null; onSaved: (a: Article) => void; onCancel: () => void }) {
  const { api, agent, meta } = useApp();
  const [v, setV] = useState({ title: article?.title ?? "", body: article?.body ?? "", category: article?.category ?? "general", tags: article?.tags.join(", ") ?? "", status: article?.status ?? "draft" });
  const action = useAction();
  const tags = splitList(v.tags);
  const problem = !v.title.trim() ? "Title is required." : !v.body.trim() ? "Body is required." : tags.length > 20 || tags.some((t) => t.length > 40) ? "Use at most 20 tags of 40 characters." : null;
  const save = () => void action.run(async () => {
    const body = { ...v, tags };
    onSaved(article ? await api.updateArticle(article.id, body) : await api.createArticle(body));
  });
  return (
    <form className="card" noValidate onSubmit={(e) => { e.preventDefault(); if (!problem) save(); }}>
      <h2>{article ? "Edit article" : "New article"}</h2>
      <Field label="Title">{(f) => <input id={f} maxLength={200} value={v.title} onChange={(e) => setV({ ...v, title: e.target.value })} />}</Field>
      <Field label="Body">{(f) => <textarea id={f} rows={10} maxLength={20000} value={v.body} onChange={(e) => setV({ ...v, body: e.target.value })} />}</Field>
      <div className="grid-fields">
        <Select label="Category" value={v.category} onChange={(c) => setV({ ...v, category: c as Article["category"] })} options={meta.categories} />
        <Select label="Status" disabled={!hasRole(agent, "supervisor")} value={v.status} onChange={(s) => setV({ ...v, status: s as Article["status"] })} options={["draft", "published", "archived"]} />
        <Field label="Tags (comma separated)">{(f) => <input id={f} value={v.tags} onChange={(e) => setV({ ...v, tags: e.target.value })} />}</Field>
      </div>
      {!hasRole(agent, "supervisor") && <p className="hint">Agents can create and edit drafts; publishing needs a supervisor.</p>}
      {problem && <p className="hint">{problem}</p>}
      <ErrorNote error={action.error} />
      <Notice>{action.notice}</Notice>
      <div className="row"><button type="submit" className="btn btn-primary" disabled={action.busy || !!problem}>Save article</button><button type="button" className="btn" onClick={onCancel}>Cancel</button></div>
    </form>
  );
}
