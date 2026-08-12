document.addEventListener("DOMContentLoaded", () => {
  const form = document.querySelector(".filters");
  const startDate = form?.querySelector('[name="start_date"]');
  const endDate = form?.querySelector('[name="end_date"]');

  if (!form || !startDate || !endDate) return;

  const toDateInput = (date) => {
    const offset = date.getTimezoneOffset() * 60_000;
    return new Date(date.getTime() - offset).toISOString().slice(0, 10);
  };

  document.querySelectorAll("[data-days]").forEach((button) => {
    button.addEventListener("click", () => {
      const days = Number(button.dataset.days);
      const end = new Date();
      const start = new Date();
      start.setDate(end.getDate() - Math.max(days - 1, 0));

      startDate.value = toDateInput(start);
      endDate.value = toDateInput(end);
      form.requestSubmit();
    });
  });
});
