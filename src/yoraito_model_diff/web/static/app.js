let diffData = null;

document.getElementById('file-a').addEventListener('change', function(e) {
    const name = e.target.files[0]?.name || 'No file selected';
    document.getElementById('name-a').textContent = name;
});

document.getElementById('file-b').addEventListener('change', function(e) {
    const name = e.target.files[0]?.name || 'No file selected';
    document.getElementById('name-b').textContent = name;
});

document.getElementById('btn-diff').addEventListener('click', async function() {
    const fileA = document.getElementById('file-a').files[0];
    const fileB = document.getElementById('file-b').files[0];
    if (!fileA || !fileB) {
        alert('Please select both files');
        return;
    }

    document.getElementById('loading').style.display = 'block';
    document.getElementById('results').style.display = 'none';

    const formData = new FormData();
    formData.append('file_a', fileA);
    formData.append('file_b', fileB);

    try {
        const response = await fetch('/api/diff', { method: 'POST', body: formData });
        if (!response.ok) {
            const err = await response.json();
            throw new Error(err.detail || 'Diff failed');
        }
        diffData = await response.json();
        renderResults(diffData);
        document.getElementById('btn-ai').disabled = false;
    } catch (e) {
        alert('Error: ' + e.message);
    } finally {
        document.getElementById('loading').style.display = 'none';
    }
});

document.getElementById('btn-ai').addEventListener('click', async function() {
    const fileA = document.getElementById('file-a').files[0];
    const fileB = document.getElementById('file-b').files[0];
    if (!fileA || !fileB) return;

    const aiContent = document.getElementById('ai-content');
    aiContent.innerHTML = '<div class="spinner"></div><p>Generating AI summary...</p>';

    const formData = new FormData();
    formData.append('file_a', fileA);
    formData.append('file_b', fileB);

    try {
        const response = await fetch('/api/ai-summary', { method: 'POST', body: formData });
        if (!response.ok) {
            const err = await response.json();
            throw new Error(err.detail || 'AI summary failed');
        }
        const data = await response.json();
        aiContent.textContent = data.summary;
        // Switch to AI tab
        document.querySelector('[data-tab="ai-summary"]').click();
    } catch (e) {
        aiContent.textContent = 'Error: ' + e.message;
    }
});

function renderResults(data) {
    document.getElementById('results').style.display = 'block';

    document.getElementById('total-changes').textContent = data.summary.total_changes;
    document.getElementById('cells-changed').textContent = data.summary.cells_changed;
    document.getElementById('cells-added').textContent = data.summary.cells_added;
    document.getElementById('cells-removed').textContent = data.summary.cells_removed;
    document.getElementById('format-changed').textContent = data.summary.cells_format_changed;

    // Sheets info
    const sheetsInfo = document.getElementById('sheets-info');
    let sheetsHtml = '<h4>Sheets</h4>';
    const list = names => names.map(escapeHtml).join(', ');
    if (data.sheets.added.length) sheetsHtml += '<p><strong>Added:</strong> ' + list(data.sheets.added) + '</p>';
    if (data.sheets.removed.length) sheetsHtml += '<p><strong>Removed:</strong> ' + list(data.sheets.removed) + '</p>';
    if ((data.sheets.renamed || []).length) sheetsHtml += '<p><strong>Renamed:</strong> ' + data.sheets.renamed.map(r => escapeHtml(r.old) + ' → ' + escapeHtml(r.new)).join(', ') + '</p>';
    if (data.sheets.unchanged.length) sheetsHtml += '<p><strong>Unchanged:</strong> ' + list(data.sheets.unchanged) + '</p>';
    sheetsInfo.innerHTML = sheetsHtml;

    // Named ranges
    const nr = document.getElementById('named-ranges');
    let nrHtml = '';
    if (data.named_ranges.added.length || data.named_ranges.removed.length || data.named_ranges.changed.length) {
        nrHtml = '<h4>Named Ranges</h4>';
        data.named_ranges.added.forEach(n => nrHtml += '<p class="added">+ ' + escapeHtml(n) + '</p>');
        data.named_ranges.removed.forEach(n => nrHtml += '<p class="removed">- ' + escapeHtml(n) + '</p>');
        data.named_ranges.changed.forEach(c => nrHtml += '<p class="changed">~ ' + escapeHtml(c.name) + ': ' + escapeHtml(c.old_ref) + ' → ' + escapeHtml(c.new_ref) + '</p>');
    }
    nr.innerHTML = nrHtml;

    renderTable(data.changes);
}

function renderTable(changes) {
    const tbody = document.getElementById('diff-body');
    tbody.innerHTML = '';
    changes.forEach(c => {
        const tr = document.createElement('tr');
        tr.className = c.type.replace('_', '-');
        tr.innerHTML = `
            <td>${escapeHtml(c.sheet)}</td>
            <td class="cell-ref">${escapeHtml(c.cell)}</td>
            <td>${escapeHtml(c.type)}</td>
            <td>${escapeHtml(String(c.old_value ?? ''))}</td>
            <td>${escapeHtml(String(c.new_value ?? ''))}</td>
        `;
        tbody.appendChild(tr);
    });
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// Tabs
document.querySelectorAll('.tab').forEach(tab => {
    tab.addEventListener('click', function() {
        document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
        this.classList.add('active');
        document.querySelectorAll('.tab-content').forEach(tc => tc.style.display = 'none');
        document.getElementById('tab-' + this.dataset.tab).style.display = 'block';
    });
});

// Filter
document.getElementById('filter-input').addEventListener('input', function() {
    filterTable();
});
document.getElementById('type-filter').addEventListener('change', function() {
    filterTable();
});

function filterTable() {
    if (!diffData) return;
    const query = document.getElementById('filter-input').value.toLowerCase();
    const typeFilter = document.getElementById('type-filter').value;
    const filtered = diffData.changes.filter(c => {
        if (typeFilter !== 'all' && c.type !== typeFilter) return false;
        if (query) {
            const text = (c.sheet + c.cell + c.type + (c.old_value || '') + (c.new_value || '')).toLowerCase();
            if (!text.includes(query)) return false;
        }
        return true;
    });
    renderTable(filtered);
}

// Export
document.querySelectorAll('.btn-export').forEach(btn => {
    btn.addEventListener('click', async function() {
        const format = this.dataset.format;
        const fileA = document.getElementById('file-a').files[0];
        const fileB = document.getElementById('file-b').files[0];
        if (!fileA || !fileB) return;

        const formData = new FormData();
        formData.append('file_a', fileA);
        formData.append('file_b', fileB);

        try {
            const response = await fetch('/api/export/' + format, { method: 'POST', body: formData });
            if (!response.ok) {
                const err = await response.json();
                throw new Error(err.detail || 'Export failed');
            }
            if (format === 'pdf') {
                const blob = await response.blob();
                const url = URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = 'diff_report.pdf';
                a.click();
                URL.revokeObjectURL(url);
            } else {
                const data = await response.json();
                const blob = new Blob([data.content], { type: 'text/plain' });
                const url = URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = 'diff_report.' + (format === 'markdown' ? 'md' : format);
                a.click();
                URL.revokeObjectURL(url);
            }
        } catch (e) {
            alert('Export error: ' + e.message);
        }
    });
});


async function compareSheets() {
    const urlA = document.getElementById('gsheet-a').value.trim();
    const urlB = document.getElementById('gsheet-b').value.trim();
    if (!urlA || !urlB) {
        alert('Please enter both Google Sheet URLs');
        return;
    }

    document.getElementById('loading').style.display = 'block';
    document.getElementById('results').style.display = 'none';

    const formData = new FormData();
    formData.append('url_a', urlA);
    formData.append('url_b', urlB);

    try {
        const response = await fetch('/api/diff-sheets', { method: 'POST', body: formData });
        if (!response.ok) {
            const err = await response.json();
            throw new Error(err.detail || 'Diff failed');
        }
        diffData = await response.json();
        renderResults(diffData);
    } catch (e) {
        alert('Error: ' + e.message);
    } finally {
        document.getElementById('loading').style.display = 'none';
    }
}
