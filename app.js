document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("[data-numeric-only]").forEach((input) => {
        input.addEventListener("input", () => {
            const cleaned = input.value.replace(/\D/g, "");
            if (input.value !== cleaned) {
                input.value = cleaned;
            }
        });
        input.addEventListener("keypress", (e) => {
            if (e.key.length === 1 && !/\d/.test(e.key)) {
                e.preventDefault();
            }
        });
    });

    const alerts = document.querySelectorAll(".alert");
    if (alerts.length) {
        setTimeout(() => {
            alerts.forEach((alert) => {
                alert.style.opacity = "0";
                alert.style.transition = "opacity 300ms ease";
                setTimeout(() => alert.remove(), 350);
            });
        }, 3500);
    }

    const categorySelect = document.querySelector('select[name="category"]');
    const categoryHidden = document.querySelector('input[name="category"][type="hidden"]');
    const educationalFields = document.querySelector("#educational-fields");
    const companyFields = document.querySelector("#company-fields");

    const institutionInput = document.querySelector('input[name="institution"]');
    const gradeInput = document.querySelector('input[name="grade"]');
    const companyInput = document.querySelector('input[name="company"]');
    const positionInput = document.querySelector('input[name="position"]');
    const areaInput = document.querySelector('input[name="area"]');

    const getCategoryValue = () => {
        if (categorySelect && categorySelect.value) {
            return categorySelect.value;
        }
        if (categoryHidden && categoryHidden.value) {
            return categoryHidden.value;
        }
        return "";
    };

    const toggleContextFields = () => {
        if (!educationalFields || !companyFields) {
            return;
        }
        const value = getCategoryValue();
        const isEducational = value === "institucion_educativa";
        const isCompany = value === "empresa";

        educationalFields.classList.toggle("active", isEducational);
        companyFields.classList.toggle("active", isCompany);

        if (institutionInput) institutionInput.required = isEducational;
        if (gradeInput) gradeInput.required = isEducational;
        if (companyInput) companyInput.required = isCompany;
        if (positionInput) positionInput.required = isCompany;
        if (areaInput) areaInput.required = isCompany;
    };

    if (categorySelect) {
        categorySelect.addEventListener("change", toggleContextFields);
    }
    if (categorySelect || categoryHidden) {
        toggleContextFields();
    }
});
