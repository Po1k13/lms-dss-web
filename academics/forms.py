from django import forms

from academics.models import AcademicYear, ClassMember, SchoolClass, Subject, TeachingAssignment


class _BootstrapMixin:
    def _style(self):
        for f in self.fields.values():
            cls = "form-select" if isinstance(f.widget, forms.Select) else "form-control"
            f.widget.attrs.setdefault("class", cls)


class PeriodeForm(_BootstrapMixin, forms.ModelForm):
    class Meta:
        model = AcademicYear
        fields = ["year_label", "semester"]
        labels = {"year_label": "Tahun ajaran (mis. 2026/2027)", "semester": "Semester"}

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._style()

    def clean_year_label(self):
        v = self.cleaned_data["year_label"].strip()
        a, _, b = v.partition("/")
        if not (len(a) == 4 and len(b) == 4 and a.isdigit() and b.isdigit() and int(b) == int(a) + 1):
            raise forms.ValidationError("Format tahun ajaran harus YYYY/YYYY berurutan, mis. 2026/2027.")
        return v


class KelasForm(_BootstrapMixin, forms.ModelForm):
    class Meta:
        model = SchoolClass
        fields = ["academic_year", "name", "grade_level"]
        labels = {"academic_year": "Periode", "name": "Nama kelas", "grade_level": "Jenjang"}

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._style()


class MapelForm(_BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Subject
        fields = ["code", "name"]
        labels = {"code": "Kode", "name": "Nama mapel"}

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._style()


class PengampuForm(_BootstrapMixin, forms.ModelForm):
    class Meta:
        model = TeachingAssignment
        fields = ["teacher", "subject", "school_class"]
        labels = {"teacher": "Guru pengampu", "subject": "Mapel", "school_class": "Kelas"}

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._style()


class AnggotaForm(_BootstrapMixin, forms.ModelForm):
    class Meta:
        model = ClassMember
        fields = ["school_class", "student"]
        labels = {"school_class": "Kelas", "student": "Siswa"}

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._style()
