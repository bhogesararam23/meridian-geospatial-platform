//! Place-name normalization matching `meridian.match.engine.normalize_name`.
//!
//! Lowercase, strip, replace non-word (Unicode) with spaces, collapse spaces.

pub fn normalize_name(s: &str) -> String {
    let lower = s.to_lowercase();
    let mut out = String::with_capacity(lower.len());
    let mut prev_space = true; // trim leading
    for ch in lower.chars() {
        let keep = ch.is_alphanumeric() || ch == '_';
        if keep {
            out.push(ch);
            prev_space = false;
        } else if !prev_space {
            out.push(' ');
            prev_space = true;
        }
    }
    while out.ends_with(' ') {
        out.pop();
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn strips_punctuation_and_case() {
        assert_eq!(normalize_name("  Wilmington, DE! "), "wilmington de");
    }

    #[test]
    fn collapses_spaces() {
        assert_eq!(normalize_name("New   Castle"), "new castle");
    }

    #[test]
    fn empty() {
        assert_eq!(normalize_name("..."), "");
    }
}
