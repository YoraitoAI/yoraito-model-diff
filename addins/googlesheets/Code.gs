/**
 * yoraito-model-diff Google Sheets Add-on
 *
 * Installation:
 * 1. Open your Google Sheet
 * 2. Go to Extensions > Apps Script
 * 3. Paste this code
 * 4. Save and refresh the sheet
 * 5. Use menu: yoraito-model-diff > Compare with Another Sheet
 *
 * Prerequisites: Local server must be running (yoraito-model-diff-web)
 */

function onOpen() {
  SpreadsheetApp.getUi()
    .createMenu('yoraito-model-diff')
    .addItem('Compare with Another Sheet...', 'compareModels')
    .addItem('Check Server Status', 'checkServer')
    .addToUi();
}

function checkServer() {
  const ui = SpreadsheetApp.getUi();
  try {
    const response = UrlFetchApp.fetch('http://localhost:17842/api/health', {
      muteHttpExceptions: true
    });
    if (response.getResponseCode() === 200) {
      ui.alert('Server Status: Online ✓\n\nyoraito-model-diff server is running on localhost:17842');
    } else {
      throw new Error('Server not responding');
    }
  } catch (e) {
    ui.alert('Server Status: Offline ✗\n\nPlease start the server:\n  yoraito-model-diff-web\n\nOr install from: https://github.com/YoraitoAI/yoraito-model-diff');
  }
}

function compareModels() {
  const ui = SpreadsheetApp.getUi();
  const response = ui.prompt(
    'Compare Models',
    'Enter the URL or ID of the second Google Sheet:',
    ui.ButtonSet.OK_CANCEL
  );

  if (response.getSelectedButton() !== ui.Button.OK) return;

  const urlB = response.getResponseText().trim();
  if (!urlB) {
    ui.alert('Please enter a valid URL or ID.');
    return;
  }

  const ss = SpreadsheetApp.getActiveSpreadsheet();
  const urlA = ss.getUrl();

  // Check server
  try {
    UrlFetchApp.fetch('http://localhost:17842/api/health', { muteHttpExceptions: true });
  } catch (e) {
    ui.alert('Server not running.\n\nPlease start: yoraito-model-diff-web\nThen try again.');
    return;
  }

  // Call the diff API
  try {
    const payload = {
      url_a: urlA,
      url_b: urlB
    };

    const options = {
      method: 'post',
      contentType: 'application/x-www-form-urlencoded',
      payload: payload,
      muteHttpExceptions: true
    };

    const apiResponse = UrlFetchApp.fetch('http://localhost:17842/api/diff-sheets', options);
    const data = JSON.parse(apiResponse.getContentText());

    if (data.detail) {
      ui.alert('Error: ' + data.detail);
      return;
    }

    // Show summary
    const summary = data.summary;
    const message = 'Diff Complete!\n\n' +
      'Total changes: ' + summary.total_changes + '\n' +
      '  Changed: ' + summary.cells_changed + '\n' +
      '  Added: ' + summary.cells_added + '\n' +
      '  Removed: ' + summary.cells_removed + '\n\n' +
      'View full results at: http://localhost:17842';

    ui.alert('Comparison Results', message, ui.ButtonSet.OK);

    // Open results in browser
    const html = HtmlService.createHtmlOutput(
      '<script>window.open("http://localhost:17842", "_blank");</script>'
    );
    ui.showModalDialog(html, 'Opening Results...');

  } catch (e) {
    ui.alert('Error: ' + e.message + '\n\nMake sure the server is running:\n  yoraito-model-diff-web');
  }
}
