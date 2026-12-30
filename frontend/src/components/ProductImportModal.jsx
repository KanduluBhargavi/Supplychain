import React from 'react';
import { useEffect, useRef, useState } from 'react';
import { ApiError, api } from '../services/api.js';
import Icon from './Icons.jsx';

const TEMPLATE = [
  'product_name,SKU,barcode,category,unit,selling_price,cost_price,reorder_level',
  'Basmati Rice,RICE001,8901234567890,Groceries,kg,125.00,95.00,10',
].join('\r\n');

function downloadTemplate() {
  const file = new Blob([TEMPLATE], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(file);
  const link = document.createElement('a');
  link.href = url;
  link.download = 'supplychain-product-import-template.csv';
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

function fileTypeError(file) {
  if (!file) return '';
  return /\.(csv|xlsx)$/i.test(file.name) ? '' : 'Choose a CSV (.csv) or Excel (.xlsx) file.';
}

function uploadErrorMessage(error) {
  if (!(error instanceof ApiError)) return 'The file could not be uploaded. Please try again.';
  if (error.status === 401) return 'Your session has expired. Sign in again and retry the import.';
  if (error.status === 403) return 'Your account does not have permission to import products. Ask a store owner or manager.';
  if (error.status === 400 || error.status === 413 || error.status === 415) return error.message || 'The file was rejected. Check its format and columns.';
  if (error.status === 0) return error.message;
  return error.message || 'The import could not be completed.';
}

function ProductImportModal({ onClose, onImported }) {
  const inputRef = useRef(null);
  const [file, setFile] = useState(null);
  const [fileError, setFileError] = useState('');
  const [uploadError, setUploadError] = useState('');
  const [summary, setSummary] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [dragging, setDragging] = useState(false);

  useEffect(() => {
    function handleKeyDown(event) {
      if (event.key === 'Escape' && !uploading) onClose();
    }
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [onClose, uploading]);

  function chooseFile(nextFile) {
    const problem = fileTypeError(nextFile);
    setFileError(problem);
    setUploadError('');
    setSummary(null);
    setFile(problem ? null : nextFile);
  }

  async function submit(event) {
    event.preventDefault();
    if (!file || uploading) return;
    setUploadError('');
    setSummary(null);
    setUploading(true);
    try {
      const result = await api.importProducts(file);
      setSummary(result);
      onImported(result);
    } catch (error) {
      setUploadError(uploadErrorMessage(error));
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className="modal-backdrop" onMouseDown={(event) => event.target === event.currentTarget && !uploading && onClose()}>
      <section className="modal-panel import-modal" role="dialog" aria-modal="true" aria-labelledby="product-import-title">
        <div className="modal-heading">
          <div>
            <span className="modal-kicker">CATALOGUE</span>
            <h2 id="product-import-title">Import products</h2>
            <p>Upload a catalogue file and we’ll check each row before adding it to your store.</p>
          </div>
          {!summary && <button className="icon-button" type="button" onClick={onClose} disabled={uploading} aria-label="Close import"><Icon name="close" /></button>}
        </div>

        <form onSubmit={submit}>
          {!summary && <>
            <div className="import-template-row">
              <div><strong>Need a starting point?</strong><span>Download the sample CSV with the supported columns.</span></div>
              <button className="button button--secondary" type="button" onClick={downloadTemplate}>Download template</button>
            </div>

            <input
              ref={inputRef}
              className="import-file-input"
              type="file"
              accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              onChange={(event) => chooseFile(event.target.files?.[0] || null)}
              aria-label="Choose a CSV or XLSX file"
            />
            <button
              className={`import-dropzone${dragging ? ' import-dropzone--dragging' : ''}${file ? ' import-dropzone--selected' : ''}`}
              type="button"
              disabled={uploading}
              onClick={() => inputRef.current?.click()}
              onDragOver={(event) => { event.preventDefault(); if (!uploading) setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={(event) => {
                event.preventDefault();
                setDragging(false);
                chooseFile(event.dataTransfer.files?.[0] || null);
              }}
            >
              <span className="import-file-icon"><Icon name="package" size={22} /></span>
              <strong>{file ? file.name : 'Drop your catalogue file here'}</strong>
              <span>{file ? `${(file.size / 1024).toFixed(1)} KB · ready to upload` : 'or click to browse · CSV and XLSX files accepted'}</span>
            </button>
            {(fileError || uploadError) && <p className="form-error" role="alert">{fileError || uploadError}</p>}

            <div className="import-columns">
              <div><strong>Required columns</strong><span>product_name, unit, selling_price</span></div>
              <div><strong>Optional columns</strong><span>SKU, barcode, category, cost_price, reorder_level</span></div>
            </div>
            <p className="import-stock-note">Imported products start with zero stock. Store ownership is determined from your signed-in account.</p>
          </>}

          {uploading && <div className="import-progress" role="status"><span className="spinner" /><span>Uploading and validating rows…</span></div>}

          {summary && (
            <section className="import-results" aria-live="polite" aria-label="Import summary">
              <h3>Import summary</h3>
              <div className="import-summary-grid">
                <div><span>Total rows</span><strong>{summary.total_rows}</strong></div>
                <div><span>Products added</span><strong className="import-success-count">{summary.successful_rows}</strong></div>
                <div><span>Products skipped</span><strong className={summary.skipped_rows ? 'import-skipped-count' : ''}>{summary.skipped_rows}</strong></div>
              </div>
              {summary.errors?.length > 0 && (
                <div className="import-error-list">
                  <strong>Rows to review</strong>
                  <ul>{summary.errors.map((error, index) => <li key={`${error.row}-${error.field}-${index}`}><b>Row {error.row}</b><span>{error.field}</span><p>{error.message}</p></li>)}</ul>
                </div>
              )}
              {summary.successful_rows > 0 && summary.skipped_rows === 0 && <p className="import-success-note">Products imported successfully! Your products have been added to your store catalogue and are ready for inventory updates.</p>}
              {summary.successful_rows > 0 && summary.skipped_rows > 0 && <p className="import-review-note">Import completed with some skipped products. The successfully imported products have been added to your catalogue. Please review the skipped rows below.</p>}
              {summary.successful_rows === 0 && <p className="import-review-note">No products were added. Please review the errors below, correct your file, and try again.</p>}
            </section>
          )}

          <div className="modal-actions">
            {summary ? (
              <button type="button" className="button button--secondary" onClick={onClose}>Close</button>
            ) : <>
              <button type="button" className="button button--secondary" onClick={onClose} disabled={uploading}>Close</button>
              <button type="submit" className="button button--primary" disabled={!file || uploading}>
                {uploading && <span className="button-spinner" />}{uploading ? 'Importing…' : 'Import products'}
              </button>
            </>}
          </div>
        </form>
      </section>
    </div>
  );
}

export default ProductImportModal;
