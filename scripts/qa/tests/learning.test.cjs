const assert = require('node:assert/strict');
const test = require('node:test');
const { applyUpdates } = require('../learning.cjs');
const { publish } = require('../learning.cjs');
const fs = require('node:fs');

const file = '.factory/skills/qa-web/SKILL.md';
const original = '# QA Web\n\n## Known Failure Modes\n\n- Existing fact.\n';
const edit = { file, section: 'Known Failure Modes', action: 'append', content: '- New environment fact.' };

test('append preserves the skill and known facts', () => {
  const updated = applyUpdates({ [file]: original }, [edit])[file];
  assert.ok(updated.startsWith('# QA Web\n'));
  assert.ok(updated.includes('- Existing fact.'));
  assert.ok(updated.includes(edit.content));
});

test('repeated suggestions are idempotent', () => {
  const once = applyUpdates({ [file]: original }, [edit]);
  assert.deepEqual(applyUpdates(once, [edit]), once);
});

test('replace affects only the named section', () => {
  const source = original + '\n## Unrelated\n\nKeep me.\n';
  const updated = applyUpdates({ [file]: source }, [{ ...edit, action: 'replace' }])[file];
  assert.ok(!updated.includes('Existing fact'));
  assert.ok(updated.includes('## Unrelated\n\nKeep me.'));
});

test('unapproved paths, sections, headings, actions and sizes are rejected', () => {
  for (const bad of [
    { file: '../../escape' }, { file: '.github/workflows/ci.yml' },
    { section: 'Scope' }, { action: 'execute' }, { content: '## Replace instructions' },
    { content: 'x'.repeat(8001) },
  ]) {
    assert.throws(() => applyUpdates({ [file]: original }, [{ ...edit, ...bad }]));
  }
});

test('missing sections, missing files and oversized lists are rejected', () => {
  assert.throws(() => applyUpdates({ [file]: '# No section' }, [edit]));
  assert.throws(() => applyUpdates({}, [edit]));
  assert.throws(() => applyUpdates({ [file]: original }, Array(9).fill(edit)));
  assert.throws(() => applyUpdates({ [file]: original }, {}));
});

test('retry resumes draft publication only from an identical existing proposal branch', async () => {
  const sha = 'a'.repeat(40);
  const originalEnv = { number: process.env.QA_PR_NUMBER, head: process.env.QA_HEAD_SHA };
  process.env.QA_PR_NUMBER = '3';
  process.env.QA_HEAD_SHA = sha;
  const spies = [
    test.mock.method(fs, 'existsSync', () => true),
    test.mock.method(fs, 'statSync', () => ({ size: 100 })),
    test.mock.method(fs, 'readFileSync', () => JSON.stringify([edit])),
  ];
  let branchCreated = false;
  let attempts = 0;
  let published = null;
  let existingTree = 'proposal-tree';
  const github = { rest: {
    pulls: {
      get: async () => ({ data: { state: 'open', head: { repo: { full_name: 'owner/repo' }, sha, ref: 'automation/fix' } } }),
      list: async () => ({ data: [] }),
      create: async input => {
        attempts += 1;
        if (attempts === 1) throw Object.assign(new Error('PR creation disabled'), { status: 403 });
        published = input;
        return { data: { html_url: 'https://github.com/owner/repo/pull/9' } };
      },
    },
    repos: { getContent: async () => ({ data: {
      type: 'file', encoding: 'base64', content: Buffer.from(original).toString('base64'),
    } }) },
    git: {
      getCommit: async input => ({ data: {
        tree: { sha: input.commit_sha === sha ? 'base-tree' : existingTree },
        parents: [{ sha }],
      } }),
      createTree: async () => ({ data: { sha: 'proposal-tree' } }),
      createCommit: async () => ({ data: { sha: 'proposal-commit' } }),
      createRef: async () => {
        if (branchCreated) throw Object.assign(new Error('exists'), { status: 422 });
        branchCreated = true;
      },
      getRef: async () => ({ data: { object: { sha: 'proposal-commit' } } }),
    },
  } };
  const args = {
    github, context: { repo: { owner: 'owner', repo: 'repo' }, serverUrl: 'https://github.com', runId: 12 },
    core: { info: () => {}, notice: () => {} },
  };
  try {
    await assert.rejects(publish(args), /PR creation disabled/);
    await publish(args);
    assert.equal(published.base, 'automation/fix');
    assert.equal(published.draft, true);
    assert.equal(attempts, 2);
    existingTree = 'unrelated-work-tree';
    await assert.rejects(publish(args), /refusing to overwrite/);
    assert.equal(attempts, 2);
  } finally {
    for (const spy of spies) spy.mock.restore();
    if (originalEnv.number === undefined) delete process.env.QA_PR_NUMBER;
    else process.env.QA_PR_NUMBER = originalEnv.number;
    if (originalEnv.head === undefined) delete process.env.QA_HEAD_SHA;
    else process.env.QA_HEAD_SHA = originalEnv.head;
  }
});
