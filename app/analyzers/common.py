from app.schemas.review import Finding


def finding(file, line, title, category, severity, certainty, explanation,
            consequence, suggestion, example="") -> Finding:
    return Finding(file=file, line=line, title=title, category=category,
                   severity=severity, certainty=certainty, explanation=explanation,
                   consequence=consequence, suggestion=suggestion, example=example)
