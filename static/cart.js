const basket = document.querySelector('#basket');
const mode = document.querySelector('#mode');
const labels = {reserve: 'Забронировать', sale: 'Оформить продажу', receipt: 'Принять поставку'};

function updateForm() {
  for (const fields of basket.querySelectorAll('fieldset')) {
    fields.hidden = fields.disabled = fields.id !== mode.value;
  }
  let kopecks = 0;
  for (const input of basket.querySelectorAll('[data-price]')) {
    kopecks += Math.round(Number(input.dataset.price) * 100) * input.value;
  }
  document.querySelector('#sum').textContent = mode.value === 'receipt'
    ? '' : 'Итого ' + (kopecks / 100).toLocaleString('ru-RU') + ' ₽';
  document.querySelector('#submit-order').textContent = labels[mode.value];
}

basket.addEventListener('input', updateForm);
basket.addEventListener('keydown', event => {
  // Enter в поле количества не должен активировать первую кнопку удаления.
  if (event.key === 'Enter' && event.target.tagName === 'INPUT') event.preventDefault();
});
basket.addEventListener('submit', event => {
  if (event.submitter?.id === 'submit-order') event.submitter.disabled = true;
});
window.addEventListener('pageshow', () => {
  document.querySelector('#submit-order').disabled = false;
  updateForm();
});
updateForm();
