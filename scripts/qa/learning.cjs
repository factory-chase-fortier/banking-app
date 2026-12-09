const fs = require('node:fs');

const ALLOWED = new Set([
  '.factory/skills/qa-web/SKILL.md',
  '.factory/skills/qa-backend/SKILL.md',
]);

function applyUpdates(files, updates) {
  if (!Array.isArray(updates) || updates.length > 8) throw new Error('Invalid update list');
  const result = { ...files };
  for (const edit of updates) {
    if (!edit || !ALLOWED.has(edit.file) || edit.section !== 'Known Failure Modes'
        || !['append', 'replace'].includes(edit.action)
        || typeof edit.content !== 'string' || !edit.content.trim()
        || edit.content.length > 8000 || /^#{1,2}\s/m.test(edit.content)) {
      throw new Error('QA update exceeds the allowed failure-catalog scope');
    }
    const source = result[edit.file];
    if (typeof source !== 'string') throw new Error('Missing target skill');
    const heading = '## Known Failure Modes';
    const start = source.indexOf(`${heading}\n`);
    if (start < 0 || source.indexOf(`${heading}\n`, start + 1) >= 0) {
      throw new Error('Missing or ambiguous target section');
    }
    const bodyStart = start + heading.length + 1;
    const nextHeading = source.slice(bodyStart).search(/^## /m);
    const end = nextHeading < 0 ? source.length : bodyStart + nextHeading;
    const current = source.slice(bodyStart, end).trim();
    const content = edit.content.trim();
    const replacement = edit.action === 'replace' ? content
      : current.includes(content) ? current : `${current}\n\n${content}`;
    result[edit.file] = `${source.slice(0, bodyStart)}\n${replacement}\n\n${source.slice(end)}`.trimEnd() + '\n';
  }
  return result;
}

async function publish({ github, context, core }) {
  const file = 'qa-results/skill-updates.json';
  if (!fs.existsSync(file)) return core.info('No learned skill updates to propose.');
  if (fs.statSync(file).size > 64000) throw new Error('QA update file too large');
  const updates = JSON.parse(fs.readFileSync(file, 'utf8'));
  if (!Array.isArray(updates) || !updates.length) return;
  const { owner, repo } = context.repo;
  const pull_number = Number(process.env.QA_PR_NUMBER);
  const sha = process.env.QA_HEAD_SHA;
  if (!Number.isSafeInteger(pull_number) || pull_number < 1 || !/^[a-f0-9]{40}$/.test(sha)) {
    throw new Error('Invalid tested PR identity');
  }
  const { data: pr } = await github.rest.pulls.get({ owner, repo, pull_number });
  if (pr.state !== 'open' || pr.head.repo?.full_name !== `${owner}/${repo}` || pr.head.sha !== sha) {
    return core.notice('PR closed, moved, or changed since QA; no learning PR created.');
  }
  const files = {};
  for (const path of ALLOWED) {
    const { data } = await github.rest.repos.getContent({ owner, repo, path, ref: sha });
    if (data.type !== 'file' || data.encoding !== 'base64') throw new Error('Unexpected skill file type');
    files[path] = Buffer.from(data.content, 'base64').toString('utf8');
  }
  const transformed = applyUpdates(files, updates);
  const changed = Object.keys(transformed).filter(path => transformed[path] !== files[path]);
  if (!changed.length) return core.info('All suggestions are already recorded.');
  const branch = `qa/catalog-pr-${pull_number}-${sha.slice(0, 12)}`;
  const existing = await github.rest.pulls.list({ owner, repo, state: 'all', head: `${owner}:${branch}` });
  if (existing.data.length) return core.info('A learning PR for this tested commit already exists.');
  const { data: commit } = await github.rest.git.getCommit({ owner, repo, commit_sha: sha });
  const { data: tree } = await github.rest.git.createTree({
    owner, repo, base_tree: commit.tree.sha,
    tree: changed.map(path => ({ path, mode: '100644', type: 'blob', content: transformed[path] })),
  });
  // Author/committer are left to GitHub's authenticated identity, never overridden.
  const { data: created } = await github.rest.git.createCommit({
    owner, repo, tree: tree.sha, parents: [sha],
    message: `chore(qa): propose learned failure catalog for PR #${pull_number}\n\nCo-authored-by: factory-droid[bot] <138933559+factory-droid[bot]@users.noreply.github.com>`,
  });
  try {
    await github.rest.git.createRef({ owner, repo, ref: `refs/heads/${branch}`, sha: created.sha });
  } catch (error) {
    if (error.status !== 422) throw error;
    const { data: ref } = await github.rest.git.getRef({ owner, repo, ref: `heads/${branch}` });
    const { data: previous } = await github.rest.git.getCommit({
      owner, repo, commit_sha: ref.object.sha,
    });
    if (previous.tree.sha !== tree.sha || previous.parents.length !== 1 || previous.parents[0].sha !== sha) {
      throw new Error('Existing learning branch differs from this proposal; refusing to overwrite it');
    }
    core.info('Resuming PR creation from the verified existing proposal branch.');
  }
  const { data: proposal } = await github.rest.pulls.create({
    owner, repo, base: pr.head.ref, head: branch, draft: true,
    title: `chore(qa): proposed testing insights from PR #${pull_number}`,
    body: `Draft failure-catalog updates from QA of ${sha} on #${pull_number}.\n\n`
      + `Only Known Failure Modes in the QA app skills changed. Review every suggestion; `
      + `nothing was applied to the source branch.\n\n`
      + `Source run: ${context.serverUrl}/${owner}/${repo}/actions/runs/${context.runId}`,
  });
  core.notice(`Draft QA skill-update PR: ${proposal.html_url}`);
}

module.exports = { applyUpdates, publish };
