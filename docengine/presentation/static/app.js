(() => {
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

  function money(value, currency) {
    const number = Number(value || 0);
    const fixed = number.toFixed(2);
    const [integer, decimals] = fixed.split('.');
    const grouped = integer.replace(/\B(?=(\d{3})+(?!\d))/g, '.');
    return `${currency === 'VES' ? 'Bs.' : '$'}${grouped},${decimals}`;
  }

  function itemRows() { return $$('.item-row'); }
  function recalculateItems() {
    const container = $('#items');
    if (!container) return;
    const currency = $('#currency')?.value || 'USD';
    let total = 0;
    itemRows().forEach(row => {
      const input = $('.item-amount', row);
      total += Number(String(input.value || 0).replace(',', '.')) || 0;
    });
    const totalNode = $('#items-total');
    if (totalNode) totalNode.textContent = money(total, currency);
  }

  function addItem(description = '', amount = '') {
    const container = $('#items');
    if (!container) return;
    const index = Date.now();
    const row = document.createElement('div');
    row.className = 'item-row';
    row.innerHTML = `
      <input name="item_description_${index}" class="item-description" placeholder="Descripción del servicio" value="${String(description).replace(/"/g, '&quot;')}" required>
      <input name="item_amount_${index}" class="item-amount" type="number" min="0" step="0.01" placeholder="0,00" value="${amount}" required>
      <button type="button" class="icon-button remove-item" title="Quitar línea">×</button>`;
    container.appendChild(row);
    const itemRequired = ['receipt', 'quote', 'payout'].includes($('#doc_type')?.value);
    row.querySelectorAll('input').forEach(input => { input.required = itemRequired; });
    row.querySelector('.remove-item').addEventListener('click', () => { row.remove(); recalculateItems(); });
    row.querySelector('.item-amount').addEventListener('input', recalculateItems);
    recalculateItems();
  }

  function updateDocumentType() {
    const type = $('#doc_type')?.value || 'receipt';
    const methodology = type === 'methodology';
    $('#methodology-fields')?.classList.toggle('hidden', !methodology);
    const itemsSection = $('#items-section');
    itemsSection?.classList.toggle('hidden', methodology);
    // Disabled controls are not submitted and, importantly, do not block the
    // browser's required-field validation while methodology is selected.
    if (itemsSection) {
      $$('input, button, select, textarea', itemsSection).forEach(control => { control.disabled = methodology; });
    }
    const setRequired = (selector, required) => {
      const control = $(selector);
      if (control) control.required = required;
    };
    const setMarker = (selector, visible) => {
      const marker = $(selector);
      if (marker) marker.textContent = visible ? '*' : '';
    };
    const needsCounterparty = ['receipt', 'payout'].includes(type);
    const needsItems = ['receipt', 'quote', 'payout'].includes(type) && !methodology;
    setRequired('#business_id', type !== 'payout');
    setRequired('#counterparty_name', needsCounterparty);
    setRequired('#counterparty_id', needsCounterparty);
    setMarker('#business-required', type !== 'payout');
    setMarker('#counterparty-required', needsCounterparty);
    setMarker('#counterparty-id-required', needsCounterparty);
    setMarker('#items-required', needsItems);
    if (itemsSection) {
      $$('.item-description, .item-amount', itemsSection).forEach(input => { input.required = needsItems; });
    }
    if (type === 'payout') {
      const business = $('#business_id');
      if (business) business.value = '';
    }
    const template = $('#template_id');
    if (template) {
      const options = $$('option', template);
      const visible = options.filter(option => !option.dataset.code || option.dataset.code === type);
      options.forEach(option => { option.hidden = !visible.includes(option); });
      if (visible.length && !visible.some(option => option.selected && !option.hidden)) {
        template.value = visible[0].value;
      }
    }
  }

  function paymentRate() { return Number($('#exchange_rate')?.value || 940.77); }
  function paymentFromUsd() {
    const usd = $('#amount_usd'); const ves = $('#amount_ves');
    if (usd && ves) ves.value = (Number(usd.value || 0) * paymentRate()).toFixed(2);
  }
  function paymentFromVes() {
    const usd = $('#amount_usd'); const ves = $('#amount_ves');
    if (usd && ves) usd.value = (Number(ves.value || 0) / paymentRate()).toFixed(2);
  }

  document.addEventListener('DOMContentLoaded', () => {
    $('#add-item')?.addEventListener('click', () => addItem());
    $$('.item-amount').forEach(input => input.addEventListener('input', recalculateItems));
    $$('.remove-item').forEach(button => button.addEventListener('click', () => {
      button.closest('.item-row')?.remove(); recalculateItems();
    }));
    ['#currency', '#exchange_rate'].forEach(selector => $(selector)?.addEventListener('change', recalculateItems));
    $('#doc_type')?.addEventListener('change', updateDocumentType);
    $('#currency')?.addEventListener('change', recalculateItems);
    $('#amount_usd')?.addEventListener('input', paymentFromUsd);
    $('#amount_ves')?.addEventListener('input', paymentFromVes);
    $('#exchange_rate')?.addEventListener('change', () => {
      if ($('#amount_usd') && Number($('#amount_usd').value || 0) > 0) paymentFromUsd();
    });
    updateDocumentType();
    recalculateItems();
    $$('form[data-confirm]').forEach(form => form.addEventListener('submit', event => {
      if (!window.confirm(form.dataset.confirm)) event.preventDefault();
    }));
  });
})();
