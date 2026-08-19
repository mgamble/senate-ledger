from enum import StrEnum


class VotingUnit(StrEnum):
    """Voting units represented in the Einstein Senate."""

    POSTDOC = "postdoc"
    GRAD_STUDENT = "grad_student"
    MED_STUDENT = "med_student"
    MSTP_STUDENT = "mstp_student"
    ANESTHESIOLOGY = "Anesthesiology"
    BIOCHEMISTRY = "Biochemistry"
    CARDIOTHORACIC_AND_VASCULAR_SURGERY = "Cardiothoracic & Vascular Surgery"
    CELL_BIOLOGY = "Cell Biology"
    DENTISTRY = "Dentistry"
    DEVELOPMENTAL_AND_MOLECULAR_BIOLOGY = "Developmental & Molecular Biology"
    EMERGENCY_MEDICINE = "Emergency Medicine"
    EPIDEMIOLOGY_AND_POPULATION_HEALTH = "Epidemiology & Population Health"
    FAMILY_AND_SOCIAL_MEDICINE = "Family & Social Medicine"
    GENETICS = "Genetics"
    LIBRARY = "Library"
    MEDICINE = "Medicine"
    MICROBIOLOGY_AND_IMMUNOLOGY = "Microbiology & Immunology"
    MOLECULAR_PHARMACOLOGY = "Molecular Pharmacology"
    NEUROLOGICAL_SURGERY = "Neurological Surgery"
    NEUROLOGY = "Neurology"
    NEUROSCIENCE = "Neuroscience"
    OBSTETRICS_GYNECOLOGY_AND_WOMENS_HEALTH = (
        "Obstetrics & Gynecology and Women's Health"
    )
    ONCOLOGY = "Oncology"
    OPHTHALMOLOGY_AND_VISUAL_SCIENCES = "Ophthalmology & Visual Sciences"
    ORTHOPAEDIC_SURGERY = "Orthopaedic Surgery"
    OTORHINOLARYNGOLOGY_HEAD_AND_NECK_SURGERY = (
        "Otorhinolaryngology - Head & Neck Surgery"
    )
    PATHOLOGY = "Pathology"
    PEDIATRICS = "Pediatrics"
    PHYSICAL_MEDICINE_AND_REHABILITATION = "Physical Medicine & Rehabilitation"
    PSYCHIATRY_AND_BEHAVIORAL_SCIENCES = "Psychiatry & Behavioral Sciences"
    RADIATION_ONCOLOGY = "Radiation Oncology"
    RADIOLOGY = "Radiology"
    SURGERY = "Surgery"
    SYSTEMS_AND_COMPUTATIONAL_BIOLOGY = "Systems & Computational Biology"
    UROLOGY = "Urology"


VOTING_UNIT_CHOICES = tuple((unit.value, unit.value) for unit in VotingUnit)
