const vscode = require('vscode');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { execFileSync } = require('child_process');

function normalizeRel(p) {
  const posixPath = p.replace(/\\/g, '/').trim();
  return path.posix.normalize(posixPath).replace(/^\.\//, '');
}

function findProvenanceDir(startDir, stopDir) {
  let current = path.resolve(startDir);
  const limit = stopDir ? path.resolve(stopDir) : null;

  while (true) {
    const candidate = path.join(current, '.provenance');
    if (fs.existsSync(candidate) && fs.statSync(candidate).isDirectory()) {
      return { provenanceDir: candidate, projectRoot: current };
    }

    if (limit && current === limit) {
      break;
    }

    const parent = path.dirname(current);
    if (parent === current) {
      break;
    }
    current = parent;
  }

  return null;
}

function extractScriptFromArgv(argv) {
  if (!Array.isArray(argv) || argv.length === 0) {
    return null;
  }

  const isInterpreter = (token) =>
    /^(?:python(?:\d+(?:\.\d+)*)?|pypy3?|bash|sh|zsh|julia|Rscript)$/i.test(
      path.basename(token)
    );

  for (let i = 0; i < argv.length; i++) {
    const token = String(argv[i] ?? '').trim();
    if (!token || token.startsWith('-')) {
      if (token === '-c' || token === '-m') {
        return null;
      }
      continue;
    }
    if (i === 0 && isInterpreter(token)) {
      continue;
    }
    return token;
  }

  return null;
}

function toRealPath(p) {
  try {
    return fs.realpathSync(p);
  } catch {
    return p;
  }
}

function resolveScriptPath(rawScript, projectRoot, targetFilePath) {
  const cleaned = rawScript.trim().replace(/^['"]|['"]$/g, '');
  if (path.isAbsolute(cleaned)) {
    return toRealPath(cleaned);
  }

  const candidates = [
    path.resolve(projectRoot, cleaned),
    path.resolve(path.dirname(targetFilePath), cleaned),
  ];

  const wsFolder = vscode.workspace.getWorkspaceFolder(vscode.Uri.file(targetFilePath));
  if (wsFolder) {
    candidates.push(path.resolve(wsFolder.uri.fsPath, cleaned));
  }

  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) {
      return toRealPath(candidate);
    }
  }

  return candidates[0];
}

function matchesTarget(entry, relTarget, projectRoot) {
  if (typeof entry !== 'string' || !entry.trim()) {
    return false;
  }

  const raw = entry.trim();
  const relEntry = path.isAbsolute(raw)
    ? normalizeRel(path.relative(projectRoot, raw))
    : normalizeRel(raw);

  return relEntry === relTarget;
}

function resolveDiffPath(data, jsonPath, provenanceDir, projectRoot) {
  const explicitKeys = ['diff', 'diff_path', 'diffpath', 'patch', 'patch_path'];
  const rawCandidates = [];

  for (const key of explicitKeys) {
    if (typeof data[key] === 'string' && data[key].trim()) {
      rawCandidates.push(data[key].trim());
    }
  }

  const stem = path.basename(jsonPath, path.extname(jsonPath));
  rawCandidates.push(
    path.join(provenanceDir, `${stem}.diff`),
    path.join(provenanceDir, `${stem}.patch`),
    path.join(provenanceDir, `${stem}.git.diff`)
  );

  for (const item of rawCandidates) {
    const resolved = path.isAbsolute(item)
      ? [item]
      : [
          path.resolve(provenanceDir, item),
          path.resolve(projectRoot, item),
        ];

    for (const candidate of resolved) {
      if (fs.existsSync(candidate) && fs.statSync(candidate).isFile()) {
        return candidate;
      }
    }
  }

  const prefixMatch = stem.match(/^(.+)_\d{8}_\d{6}$/);
  if (prefixMatch) {
    const scriptPrefix = `${prefixMatch[1]}_`;
    const targetMs = Date.parse(data.time || '') || fs.statSync(jsonPath).mtimeMs;
    const candidates = fs
      .readdirSync(provenanceDir)
      .filter((name) => name.startsWith(scriptPrefix) && name.endsWith('.diff'))
      .map((name) => {
        const full = path.join(provenanceDir, name);
        const tsMatch = name.match(/_(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})\.diff$/);
        const fileMs = tsMatch
          ? new Date(
              Number(tsMatch[1]),
              Number(tsMatch[2]) - 1,
              Number(tsMatch[3]),
              Number(tsMatch[4]),
              Number(tsMatch[5]),
              Number(tsMatch[6])
            ).getTime()
          : fs.statSync(full).mtimeMs;
        return { full, delta: Math.abs(fileMs - targetMs) };
      })
      .filter((item) => item.delta <= 5 * 60 * 1000)
      .sort((a, b) => a.delta - b.delta);

    if (candidates.length > 0) {
      return candidates[0].full;
    }
  }

  return null;
}

function extractFilePatch(fullDiff, relPath) {
  const normalizedTarget = normalizeRel(relPath);
  const sections = fullDiff.split(/(?=^diff --git )/m);

  for (const section of sections) {
    const headerMatch = section.match(/^diff --git a\/(.+?) b\/(.+?)$/m);
    if (!headerMatch) {
      continue;
    }
    const aPath = normalizeRel(headerMatch[1]);
    const bPath = normalizeRel(headerMatch[2]);
    if (aPath === normalizedTarget || bPath === normalizedTarget) {
      return section;
    }
  }

  return null;
}

function applyPatchInTemp(baseContent, relPath, patchText) {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'provenance-snapshot-'));
  try {
    const filePath = path.join(tmpDir, relPath);
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, baseContent, 'utf8');

    const patchPath = path.join(tmpDir, '__single.patch');
    const normalizedPatch = patchText.endsWith('\n') ? patchText : `${patchText}\n`;
    fs.writeFileSync(patchPath, normalizedPatch, 'utf8');

    execFileSync(
      'git',
      ['apply', '--recount', '--whitespace=nowarn', patchPath],
      { cwd: tmpDir, encoding: 'utf8', stdio: 'pipe' }
    );

    return fs.readFileSync(filePath, 'utf8');
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
}

function buildSnapshotContent(params) {
  const repoRoot = params.get('repo');
  const commit = params.get('commit');
  const relPath = params.get('path');
  const dirty = params.get('dirty') === '1';
  const diffPath = params.get('diff') || '';

  const baseContent = execFileSync(
    'git',
    ['-C', repoRoot, 'show', `${commit}:${relPath}`],
    { encoding: 'utf8', maxBuffer: 20 * 1024 * 1024 }
  );

  if (!dirty) {
    return baseContent;
  }

  if (!diffPath || !fs.existsSync(diffPath)) {
    vscode.window.showWarningMessage(
      'Запуск помечен dirty, но файл diff не найден — показан чистый коммит.'
    );
    return baseContent;
  }

  const fullDiff = fs.readFileSync(diffPath, 'utf8');
  if (!fullDiff.trim()) {
    return baseContent;
  }

  const filePatch = fullDiff.includes('diff --git ')
    ? extractFilePatch(fullDiff, relPath)
    : fullDiff;

  if (!filePatch) {
    return baseContent;
  }

  try {
    return applyPatchInTemp(baseContent, relPath, filePatch);
  } catch (err) {
    vscode.window.showWarningMessage(
      `Не удалось применить diff (${err.message.trim()}) — показан чистый коммит.`
    );
    return baseContent;
  }
}

function findMatchingRuns(targetFilePath, provenanceDir, projectRoot) {
  const relTarget = normalizeRel(path.relative(projectRoot, targetFilePath));
  const matches = [];

  const files = fs
    .readdirSync(provenanceDir)
    .filter((name) => name.toLowerCase().endsWith('.json'));

  for (const name of files) {
    const jsonPath = path.join(provenanceDir, name);
    let data;
    try {
      data = JSON.parse(fs.readFileSync(jsonPath, 'utf8'));
    } catch {
      continue;
    }

    const modified = Array.isArray(data.modified) ? data.modified : [];
    const created = Array.isArray(data.created) ? data.created : [];
    const hitModified = modified.some((item) => matchesTarget(item, relTarget, projectRoot));
    const hitCreated = created.some((item) => matchesTarget(item, relTarget, projectRoot));

    if (!hitModified && !hitCreated) {
      continue;
    }

    const rawScript = extractScriptFromArgv(data.argv);
    if (!rawScript) {
      continue;
    }

    const scriptPath = resolveScriptPath(rawScript, projectRoot, targetFilePath);
    const timeStr = typeof data.time === 'string' ? data.time : '';
    const timestamp = Date.parse(timeStr) || fs.statSync(jsonPath).mtimeMs;
    const diffPath = resolveDiffPath(data, jsonPath, provenanceDir, projectRoot);

    matches.push({
      scriptPath,
      timeStr: timeStr || name,
      timestamp,
      commit: typeof data.commit === 'string' ? data.commit.trim() : '',
      describe: data.describe || '',
      dirty: Boolean(data.dirty),
      diffPath,
      field: hitModified ? 'modified' : 'created',
      jsonName: name,
    });
  }

  matches.sort((a, b) => b.timestamp - a.timestamp);
  return matches;
}

async function pickRunForTarget(uri) {
  const targetUri =
    uri ||
    vscode.window.activeTextEditor?.document.uri ||
    vscode.window.tabGroups.activeTabGroup.activeTab?.input?.uri;

  if (!targetUri || targetUri.scheme !== 'file') {
    vscode.window.showWarningMessage('Не удалось определить путь к файлу.');
    return null;
  }

  const targetPath = targetUri.fsPath;
  const wsFolder = vscode.workspace.getWorkspaceFolder(targetUri);
  const found = findProvenanceDir(path.dirname(targetPath), wsFolder?.uri.fsPath);

  if (!found) {
    vscode.window.showInformationMessage('Папка .provenance не найдена.');
    return null;
  }

  const runs = findMatchingRuns(targetPath, found.provenanceDir, found.projectRoot);
  if (runs.length === 0) {
    vscode.window.showInformationMessage(
      `Файл "${path.basename(targetPath)}" не найден в .provenance/*.json.`
    );
    return null;
  }

  if (runs.length === 1) {
    return runs[0];
  }

  const picked = await vscode.window.showQuickPick(
    runs.map((run) => ({
      label: path.basename(run.scriptPath),
      description: `${run.timeStr}${run.dirty ? ' (dirty)' : ''}`,
      detail: `${run.scriptPath}  [${run.field} в ${run.jsonName}]`,
      run,
    })),
    { placeHolder: 'Найдено несколько запусков — выберите нужный' }
  );

  return picked ? picked.run : null;
}

function activate(context) {
  const snapshotProvider = new (class {
    provideTextDocumentContent(uri) {
      return buildSnapshotContent(new URLSearchParams(uri.query));
    }
  })();

  context.subscriptions.push(
    vscode.workspace.registerTextDocumentContentProvider(
      'provenance-snapshot',
      snapshotProvider
    )
  );

  const openParent = vscode.commands.registerCommand('openParentScript.open', async (uri) => {
    const chosen = await pickRunForTarget(uri);
    if (!chosen) {
      return;
    }

    if (!fs.existsSync(chosen.scriptPath)) {
      vscode.window.showWarningMessage(`Скрипт не найден на диске: ${chosen.scriptPath}`);
      return;
    }

    await vscode.window.showTextDocument(vscode.Uri.file(chosen.scriptPath));
  });

  const openSnapshot = vscode.commands.registerCommand(
    'openParentScript.openSnapshot',
    async (uri) => {
      const chosen = await pickRunForTarget(uri);
      if (!chosen) {
        return;
      }

      if (!chosen.commit) {
        vscode.window.showWarningMessage(
          `В записи ${chosen.jsonName} отсутствует поле commit.`
        );
        return;
      }

      try {
        const repoRoot = execFileSync(
          'git',
          ['-C', path.dirname(chosen.scriptPath), 'rev-parse', '--show-toplevel'],
          { encoding: 'utf8' }
        ).trim();

        const relPath = path.relative(repoRoot, chosen.scriptPath).replace(/\\/g, '/');
        const shortCommit = chosen.commit.slice(0, 8);
        const tag = chosen.dirty && chosen.diffPath ? `${shortCommit}+dirty` : shortCommit;
        const query = new URLSearchParams({
          repo: repoRoot,
          commit: chosen.commit,
          path: relPath,
          dirty: chosen.dirty ? '1' : '0',
          diff: chosen.diffPath || '',
          t: String(chosen.timestamp),
        }).toString();

        const snapshotUri = vscode.Uri.parse(
          `provenance-snapshot:/${tag}-${path.basename(chosen.scriptPath)}?${query}`
        );

        const doc = await vscode.workspace.openTextDocument(snapshotUri);
        await vscode.window.showTextDocument(doc, { preview: false });
      } catch (err) {
        vscode.window.showErrorMessage(`Не удалось открыть снимок скрипта: ${err.message}`);
      }
    }
  );

  context.subscriptions.push(openParent, openSnapshot);
}

function deactivate() {}

module.exports = { activate, deactivate };
