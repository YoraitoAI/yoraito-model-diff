/**
 * yoraito-model-diff Google Sheets Add-on
 * Compare two Google Sheets models. All processing runs locally.
 */

function onOpen() {
  SpreadsheetApp.getUi()
    .createMenu('yoraito-model-diff')
    .addItem('Compare with Another Sheet...', 'compareModels')
    .addToUi();
}

function compareModels() {
  const ui = SpreadsheetApp.getUi();
  const response = ui.prompt('Enter the URL or ID of the second Google Sheet to compare:');
  if (response.getSelectedButton() !== ui.Button.OK) return;

  const urlB = response.getResponseText();
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  const urlA = ss.getUrl();

  // Open the local web app with both URLs
  const webUrl = 'http://localhost:17842?sheet_a=' + encodeURIComponent(urlA) + '&sheet_b=' + encodeURIComponent(urlB);
  ui.alert('Opening comparison view...\n\nMake sure the local server is running:\n  yoraito-model-diff-web\n\nURL: ' + webUrl);

  // For Google Sheets, we can also use the MCP API directly
  // by calling the local server
  const html = HtmlService.createHtmlOutput(
    '<script>window.open("' + webUrl + '", "_blank");</script>'
  );
  ui.showModalDialog(html, 'Opening Comparison');
}
