import { useState, type FormEvent } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, Cpu, PlugZap, Plus, RefreshCw, ShieldAlert, Trash2 } from 'lucide-react';
import { PageContainer, PageHeader } from '@components/layout/PageLayout';
import { Button } from '@components/ui/button';
import { ErrorState } from '@components/shared/ErrorState';
import { LoadingSpinner } from '@components/shared/LoadingSpinner';
import { aiApi, type LLMProviderConfig, type LLMProviderInput } from '@services/api/aiApi';
import { useActiveOrganization } from '@services/organization';

const PROVIDER_TYPES: Array<{ value: LLMProviderInput['provider_type']; label: string; defaultModel: string }> = [
  { value: 'openai', label: 'OpenAI', defaultModel: 'gpt-4o-mini' },
  { value: 'azure_openai', label: 'Azure OpenAI', defaultModel: 'gpt-4o' },
  { value: 'gemini', label: 'Google Gemini', defaultModel: 'gemini-2.5-flash' },
  { value: 'claude', label: 'Anthropic Claude', defaultModel: 'claude-3-5-sonnet-latest' },
  { value: 'ollama', label: 'Ollama (Local)', defaultModel: 'llama3.2:3b' },
  { value: 'custom', label: 'Custom OpenAI-Compatible', defaultModel: 'gpt-4o-mini' },
];

export function ProviderManagementPage() {
  const organizationId = useActiveOrganization();
  const queryClient = useQueryClient();
  const [showForm, setShowForm] = useState(false);
  const [name, setName] = useState('');
  const [providerType, setProviderType] = useState<LLMProviderInput['provider_type']>('openai');
  const [baseUrl, setBaseUrl] = useState('');
  const [model, setModel] = useState('gpt-4o-mini');
  const [apiKey, setApiKey] = useState('');
  const [apiVersion, setApiVersion] = useState('2024-10-21');
  const [timeoutSeconds, setTimeoutSeconds] = useState(60);
  const [maxTokens, setMaxTokens] = useState(1024);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const providersQuery = useQuery({
    queryKey: ['llmProviders', organizationId],
    queryFn: () => aiApi.listProviders(organizationId),
    enabled: !!organizationId,
  });

  const usageQuery = useQuery({
    queryKey: ['llmUsageSummary', organizationId],
    queryFn: () => aiApi.usageSummary(organizationId),
    enabled: !!organizationId,
  });

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!organizationId || !name.trim() || !model.trim()) return;
    setBusy(true);
    setError('');
    try {
      await aiApi.createProvider(organizationId, {
        name: name.trim(),
        provider_type: providerType,
        base_url: baseUrl.trim(),
        model: model.trim(),
        api_key: apiKey || undefined,
        is_local: providerType === 'ollama',
        timeout_seconds: timeoutSeconds,
        max_tokens: maxTokens,
      });
      setName('');
      setBaseUrl('');
      setApiKey('');
      setShowForm(false);
      await queryClient.invalidateQueries({ queryKey: ['llmProviders', organizationId] });
    } catch {
      setError('Could not save provider configuration. Verify permissions and inputs.');
    } finally {
      setBusy(false);
    }
  };

  const runTest = async (item: LLMProviderConfig) => {
    setBusy(true);
    setError('');
    try {
      await aiApi.testProvider(organizationId, item.id);
      await queryClient.invalidateQueries({ queryKey: ['llmProviders', organizationId] });
    } catch {
      setError(`Connection test failed for ${item.name}.`);
    } finally {
      setBusy(false);
    }
  };

  const toggleActive = async (item: LLMProviderConfig, makeDefault = false) => {
    setBusy(true);
    setError('');
    try {
      await aiApi.activateProvider(organizationId, item.id, makeDefault ? { is_default: true } : { is_active: !item.is_active });
      await queryClient.invalidateQueries({ queryKey: ['llmProviders', organizationId] });
    } catch {
      setError(`Could not update ${item.name}.`);
    } finally {
      setBusy(false);
    }
  };

  const removeProvider = async (item: LLMProviderConfig) => {
    setBusy(true);
    setError('');
    try {
      await aiApi.deleteProvider(organizationId, item.id);
      await queryClient.invalidateQueries({ queryKey: ['llmProviders', organizationId] });
    } catch {
      setError(`Could not delete ${item.name}.`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <PageContainer>
      <PageHeader
        title="AI Provider Management"
        subtitle="Configure OpenAI, Gemini, Claude, Ollama, and custom OpenAI-compatible endpoints with encrypted server-side credentials."
      />
      <div className="page-content space-y-6">
        {usageQuery.data && (
          <section className="grid gap-4 sm:grid-cols-4">
            <div className="surface p-4"><p className="text-xs text-slate-400">Total Requests</p><p className="mt-1 text-2xl font-semibold">{usageQuery.data.data.total_requests}</p></div>
            <div className="surface p-4"><p className="text-xs text-slate-400">Input Tokens</p><p className="mt-1 text-2xl font-semibold">{usageQuery.data.data.total_input_tokens}</p></div>
            <div className="surface p-4"><p className="text-xs text-slate-400">Output Tokens</p><p className="mt-1 text-2xl font-semibold">{usageQuery.data.data.total_output_tokens}</p></div>
            <div className="surface p-4"><p className="text-xs text-slate-400">Avg Latency</p><p className="mt-1 text-2xl font-semibold">{usageQuery.data.data.avg_latency_ms} ms</p></div>
          </section>
        )}

        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">Configured Providers</h2>
          <Button onClick={() => setShowForm((v) => !v)} className="bg-emerald-600 text-white hover:bg-emerald-500">
            <Plus className="h-4 w-4" /> Add Provider
          </Button>
        </div>

        {error && <div role="alert" className="rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-700 dark:text-red-200">{error}</div>}

        {showForm && (
          <form onSubmit={(e) => void submit(e)} className="surface grid gap-4 p-5 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-medium text-slate-600 dark:text-slate-400">Provider Name</label>
              <input value={name} onChange={(e) => setName(e.target.value)} required placeholder="e.g. Enterprise OpenAI" className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 dark:text-slate-400">Provider Type</label>
              <select
                value={providerType}
                onChange={(e) => {
                  const val = e.target.value as LLMProviderInput['provider_type'];
                  setProviderType(val);
                  const found = PROVIDER_TYPES.find((p) => p.value === val);
                  if (found) setModel(found.defaultModel);
                }}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              >
                {PROVIDER_TYPES.map((p) => <option key={p.value} value={p.value}>{p.label}</option>)}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 dark:text-slate-400">
                {providerType === 'azure_openai' ? 'Azure Deployment Name' : 'Model Identifier'}
              </label>
              <input
                value={model}
                onChange={(e) => setModel(e.target.value)}
                required
                placeholder={providerType === 'azure_openai' ? 'e.g. my-gpt4o-deployment' : 'gpt-4o-mini'}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 dark:text-slate-400">
                {providerType === 'azure_openai' ? 'Azure Resource Endpoint' : 'API Endpoint (Optional for cloud)'}
              </label>
              <input
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                required={providerType === 'azure_openai'}
                placeholder={providerType === 'azure_openai' ? 'https://YOUR-RESOURCE.openai.azure.com/' : 'https://...'}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              />
            </div>
            {providerType === 'azure_openai' && (
              <div>
                <label className="block text-xs font-medium text-slate-600 dark:text-slate-400">Azure API Version</label>
                <input
                  value={apiVersion}
                  onChange={(e) => setApiVersion(e.target.value)}
                  required
                  placeholder="2024-10-21"
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                />
              </div>
            )}
            <div>
              <label className="block text-xs font-medium text-slate-600 dark:text-slate-400">API Key (Encrypted at rest, never displayed)</label>
              <input type="password" value={apiKey} onChange={(e) => setApiKey(e.target.value)} placeholder="sk-..." className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100" />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-slate-600 dark:text-slate-400">Timeout (s)</label>
                <input type="number" min={1} value={timeoutSeconds} onChange={(e) => setTimeoutSeconds(Number(e.target.value))} className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100" />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 dark:text-slate-400">Max Tokens</label>
                <input type="number" min={64} value={maxTokens} onChange={(e) => setMaxTokens(Number(e.target.value))} className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100" />
              </div>
            </div>
            <div className="sm:col-span-2 flex justify-end gap-2">
              <Button type="button" onClick={() => setShowForm(false)}>Cancel</Button>
              <Button type="submit" disabled={busy} className="bg-emerald-600 text-white">{busy ? 'Saving...' : 'Save Provider'}</Button>
            </div>
          </form>
        )}

        {providersQuery.isLoading && <LoadingSpinner text="Loading AI providers..." />}
        {providersQuery.isError && <ErrorState message="Could not load AI providers." retry={() => void providersQuery.refetch()} />}

        <div className="grid gap-4 md:grid-cols-2">
          {providersQuery.data?.data.results.map((item) => (
            <article key={item.id} className="surface space-y-3 p-5">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h3 className="flex items-center gap-2 font-semibold">
                    <Cpu className="h-4 w-4 text-emerald-400" />
                    {item.name}
                    {item.is_default && <span className="rounded-full bg-emerald-500/20 px-2 py-0.5 text-[11px] text-emerald-300">Default</span>}
                  </h3>
                  <p className="mt-1 text-xs text-slate-400">{item.provider_type.toUpperCase()} · {item.model}</p>
                </div>
                <span className={`rounded-full px-2.5 py-0.5 text-xs ${item.is_active ? 'bg-emerald-500/15 text-emerald-300' : 'bg-slate-700 text-slate-300'}`}>
                  {item.is_active ? 'Active' : 'Disabled'}
                </span>
              </div>
              <div className="flex items-center gap-2 text-xs text-slate-400">
                {item.last_health_status === true && <span className="flex items-center gap-1 text-emerald-400"><CheckCircle2 className="h-3.5 w-3.5" /> Healthy</span>}
                {item.last_health_status === false && <span className="flex items-center gap-1 text-amber-400"><ShieldAlert className="h-3.5 w-3.5" /> {item.last_health_error || 'Unavailable'}</span>}
                {item.has_api_key && <span>· Credential stored</span>}
              </div>
              <div className="flex flex-wrap gap-2 pt-2">
                <Button disabled={busy} onClick={() => void runTest(item)}><PlugZap className="h-3.5 w-3.5" /> Test</Button>
                <Button disabled={busy} onClick={() => void toggleActive(item)}><RefreshCw className="h-3.5 w-3.5" /> {item.is_active ? 'Disable' : 'Enable'}</Button>
                {!item.is_default && <Button disabled={busy} onClick={() => void toggleActive(item, true)}>Set Default</Button>}
                <Button disabled={busy} onClick={() => void removeProvider(item)}><Trash2 className="h-3.5 w-3.5" /></Button>
              </div>
            </article>
          ))}
        </div>
      </div>
    </PageContainer>
  );
}
