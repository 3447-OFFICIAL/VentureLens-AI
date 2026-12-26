"use client";

import { useState } from "react";
import { useMe } from "@/components/me";
import { Badge, Button, Card, Empty, ErrorNote, Field, Form, Input, Loading, PageHeader, Pager, Select, useAction } from "@/components/ui";
import { api, useData } from "@/lib/api";
import { day } from "@/lib/format";
import type { Company, Member, Task } from "@/lib/types";

const PAGE = 50;

export default function Tasks() {
  const { canWrite } = useMe();
  const [page, setPage] = useState(0);
  // One extra row tells us whether another page follows.
  const { data, error, reload } = useData<Task[]>(`/tasks?limit=${PAGE + 1}&offset=${page * PAGE}`);
  const { data: companies } = useData<Company[]>("/companies?limit=500");
  const { data: members } = useData<Member[]>("/firm/members");
  const action = useAction();
  const write = async (work: () => Promise<unknown>) => { await action.run(work); reload(); };
  const nameOf = (list: { id: string; name?: string; full_name?: string }[] | undefined, id: string | null) => {
    const found = list?.find((x) => x.id === id);
    return found?.name ?? found?.full_name;
  };

  return (
    <>
      <PageHeader title="Tasks" subtitle="Follow-ups for your team, ordered by due date." />
      <Card>
        <ErrorNote message={action.error} />
        {!data ? <Loading error={error} /> : data.length === 0 ? <Empty>No tasks.</Empty> : (
          <ul className="divide-y divide-border">
            {data.slice(0, PAGE).map((task) => (
              <li key={task.id} className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm">
                <div>
                  <p className={task.status === "done" ? "text-muted-foreground line-through" : "font-medium"}>{task.title}</p>
                  <p className="text-xs text-muted-foreground">
                    {[nameOf(companies, task.company_id), nameOf(members, task.assignee_id), task.due && `due ${day(task.due)}`].filter(Boolean).join(" · ")}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Badge tone={task.priority === "High" ? "warn" : "neutral"}>{task.priority}</Badge>
                  <Select aria-label={`Status of ${task.title}`} value={task.status} disabled={!canWrite} className="w-36"
                    onChange={(e) => write(() => api(`/tasks/${task.id}`, "PATCH", { status: e.target.value, version: task.version }))}>
                    <option value="todo">To do</option><option value="in_progress">In progress</option><option value="done">Done</option>
                  </Select>
                  {canWrite && <Button variant="danger" onClick={() => {
                    if (window.confirm(`Delete the task "${task.title}"?`)) write(() => api(`/tasks/${task.id}`, "DELETE"));
                  }}>Delete</Button>}
                </div>
              </li>
            ))}
          </ul>
        )}
        {data && (page > 0 || data.length > PAGE) && <Pager label="tasks" page={page} more={data.length > PAGE} onChange={setPage} />}
      </Card>
      {canWrite && (
        <Card title="New task" className="max-w-2xl">
          <Form submit="Create task" onSubmit={async (v) => { await api("/tasks", "POST", v); reload(); }}>
            <Field label="Title"><Input name="title" required maxLength={300} /></Field>
            <div className="grid gap-3 sm:grid-cols-4">
              <Field label="Company"><Select name="company_id"><option value="">None</option>{companies?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select></Field>
              <Field label="Owner"><Select name="assignee_id"><option value="">Nobody</option>{members?.map((m) => <option key={m.id} value={m.id}>{m.full_name}</option>)}</Select></Field>
              <Field label="Priority"><Select name="priority" defaultValue="Medium"><option>Low</option><option>Medium</option><option>High</option></Select></Field>
              <Field label="Due"><Input name="due" type="date" /></Field>
            </div>
          </Form>
        </Card>
      )}
    </>
  );
}
