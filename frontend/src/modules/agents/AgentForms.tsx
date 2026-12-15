import { useState } from 'react';
import type { FormEvent } from 'react';
import { Button } from '@components/ui/button';
import type { AgentConfiguration, AgentPolicyConfiguration } from '../../types/agents';

export const purposes = ['privacy_analysis', 'summarization', 'compliance_review'];
const classifications = ['PUBLIC', 'INTERNAL', 'CONFIDENTIAL', 'RESTRICTED'];
const defaultScope = {
  permitted_purposes: ['privacy_analysis'], allowed_providers: ['ollama'],
  allowed_classifications: ['INTERNAL', 'CONFIDENTIAL'], allowed_fields: ['text'],
};

function ScopeChoices({ label, options, value, onChange }: {
  label: string; options: string[]; value: string[]; onChange: (value: string[]) => void;
}) {
  return <fieldset className="space-y-2"><legend className="mb-2 text-sm text-slate-300">{label}</legend>
    <div className="flex flex-wrap gap-3">{options.map((option) => <label key={option} className="flex items-center gap-2 text-xs">
      <input type="checkbox" checked={value.includes(option)} onChange={(event) => onChange(
        event.target.checked ? [...value, option] : value.filter((item) => item !== option),
      )} />{option}
    </label>)}</div>
  </fieldset>;
}

export function AgentForm({ initial, busy, onSave }: {
  initial?: AgentConfiguration; busy: boolean; onSave: (value: AgentConfiguration) => Promise<void>;
}) {
  const [form, setForm] = useState<AgentConfiguration>(initial || {
    ...defaultScope, name: '', description: '', agent_type: 'PRIVACY_ASSISTANT',
    trust_level: 'RESTRICTED', allowed_operations: ['INSPECT'], allowed_sources: ['UPLOADED_DOCUMENT'], rate_limit: 10,
  });
  const submit = (event: FormEvent) => { event.preventDefault(); void onSave(form); };
  return <form onSubmit={submit} className="surface space-y-4 p-5">
    <h2 className="font-semibold">{initial ? 'Edit agent permissions' : 'Register an agent'}</h2>
    <p className="text-sm text-slate-400">An agent is an identity for a specific AI task. Registration lets the gateway check what it may do. Grant only the permissions it needs, and keep its one-time credential in a secure place.</p>
    <label className="block text-sm">Agent name<input required maxLength={120} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
    <label className="block text-sm">Description<textarea maxLength={500} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></label>
    <div className="grid gap-4 sm:grid-cols-3">
      <label className="text-sm">Agent type<select value={form.agent_type} onChange={(e) => setForm({ ...form, agent_type: e.target.value === 'COMPLIANCE_ASSISTANT' ? 'COMPLIANCE_ASSISTANT' : 'PRIVACY_ASSISTANT' })}><option>PRIVACY_ASSISTANT</option><option>COMPLIANCE_ASSISTANT</option></select></label>
      <label className="text-sm">Trust level<select value={form.trust_level} onChange={(e) => setForm({ ...form, trust_level: e.target.value === 'TRUSTED' ? 'TRUSTED' : 'RESTRICTED' })}><option>RESTRICTED</option><option>TRUSTED</option></select></label>
      <label className="text-sm">Executions per minute<input type="number" min={1} max={60} required value={form.rate_limit} onChange={(e) => setForm({ ...form, rate_limit: Number(e.target.value) })} /></label>
    </div>
    <ScopeChoices label="Allowed operations" options={['INSPECT', 'SUMMARIZE']} value={form.allowed_operations} onChange={(value) => setForm({ ...form, allowed_operations: value })} />
    <ScopeChoices label="Allowed classifications" options={classifications} value={form.allowed_classifications} onChange={(value) => setForm({ ...form, allowed_classifications: value })} />
    <ScopeChoices label="Permitted purposes" options={purposes} value={form.permitted_purposes} onChange={(value) => setForm({ ...form, permitted_purposes: value })} />
    <p className="text-xs text-slate-400">Scope: owner-uploaded organization documents · text field only · Ollama / LOCAL_ONLY. No database or external-provider access.</p>
    <Button disabled={busy || !form.allowed_operations.length || !form.allowed_classifications.length || !form.permitted_purposes.length}>{busy ? 'Saving…' : initial ? 'Save agent configuration' : 'Register agent'}</Button>
  </form>;
}

export function AgentPolicyForm({ initial, busy, onSave }: {
  initial?: AgentPolicyConfiguration; busy: boolean; onSave: (value: AgentPolicyConfiguration) => Promise<void>;
}) {
  const [form, setForm] = useState<AgentPolicyConfiguration>(initial || {
    ...defaultScope, name: '', protection_action: 'full_redaction', risk_threshold: 75, require_approval: false,
    max_document_age_days: 365, response_retention_minutes: 60,
  });
  return <form onSubmit={(event) => { event.preventDefault(); void onSave(form); }} className="surface space-y-4 p-5">
    <h2 className="font-semibold">{initial ? 'Edit gateway policy' : 'Create gateway policy'}</h2>
    <p className="text-sm text-slate-400">Policies limit permitted purposes and data sensitivity, choose protection and determine when a separate reviewer is needed. The gateway always verifies protected data before release.</p>
    <label className="block text-sm">Policy name<input required maxLength={120} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
    <ScopeChoices label="Allowed classifications" options={classifications} value={form.allowed_classifications} onChange={(value) => setForm({ ...form, allowed_classifications: value })} />
    <ScopeChoices label="Permitted purposes" options={purposes} value={form.permitted_purposes} onChange={(value) => setForm({ ...form, permitted_purposes: value })} />
    <div className="grid gap-4 sm:grid-cols-2">
      <label className="text-sm">Protection action<select value={form.protection_action} onChange={(e) => setForm({ ...form, protection_action: e.target.value })}>{['full_redaction', 'pseudonymize', 'partial_mask', 'tokenize', 'generalize'].map((value) => <option key={value}>{value}</option>)}</select></label>
      <label className="text-sm">Review threshold (0–100)<input type="number" required min={0} max={100} value={form.risk_threshold} onChange={(e) => setForm({ ...form, risk_threshold: Number(e.target.value) })} /></label>
    </div>
    <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.require_approval} onChange={(e) => setForm({ ...form, require_approval: e.target.checked })} />Require a different authorized human reviewer</label>
    <div className="grid gap-4 sm:grid-cols-2">
      <label className="text-sm">Maximum document age (days)<input type="number" required min={1} max={3650} value={form.max_document_age_days} onChange={(e) => setForm({ ...form, max_document_age_days: Number(e.target.value) })} /></label>
      <label className="text-sm">Protected response retention (minutes)<input type="number" required min={1} max={1440} value={form.response_retention_minutes} onChange={(e) => setForm({ ...form, response_retention_minutes: Number(e.target.value) })} /></label>
    </div>
    <p className="text-xs text-slate-400">All gateway policies apply together; restrictions intersect and stronger protection wins. Existing enterprise policies remain authoritative. Failed verification is never reviewable.</p>
    <Button disabled={busy || !form.allowed_classifications.length || !form.permitted_purposes.length}>{busy ? 'Saving…' : initial ? 'Save gateway policy' : 'Create gateway policy'}</Button>
  </form>;
}
