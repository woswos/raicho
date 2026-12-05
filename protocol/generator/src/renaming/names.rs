use syn::{FnArg, Pat, Signature};

// A type parameter and a value binding can share a name without conflict, so each binding remembers its namespace.
#[derive(Clone, Copy, PartialEq)]
pub enum Namespace {
    Type,
    Value,
}

// Typify names generic parameters and arguments with single letters, which the naming rule forbids.
const REPLACEMENTS: [(&str, &str); 3] = [("D", "Deserializer"), ("e", "error"), ("f", "formatter")];

pub fn is_short(name: &str) -> bool {
    name.chars().count() == 1 && name.chars().all(char::is_alphabetic)
}

pub fn replacement(name: &str) -> &'static str {
    REPLACEMENTS
        .iter()
        .find(|(short, _)| *short == name)
        .map(|(_, long)| *long)
        .unwrap_or_else(|| panic!("Typify emitted the single-letter name {name}, which needs a replacement."))
}

fn pattern_name(pattern: &Pat) -> Option<String> {
    match pattern {
        Pat::Ident(binding) => Some(binding.ident.to_string()),
        Pat::Type(typed) => pattern_name(&typed.pat),
        _ => None,
    }
}

pub fn value_name(pattern: &Pat) -> Option<(String, Namespace)> {
    pattern_name(pattern).map(|name| (name, Namespace::Value))
}

pub fn signature_names(signature: &Signature) -> Vec<(String, Namespace)> {
    let parameters = signature
        .generics
        .type_params()
        .map(|parameter| (parameter.ident.to_string(), Namespace::Type));
    let arguments = signature.inputs.iter().filter_map(|input| match input {
        FnArg::Typed(typed) => value_name(&typed.pat),
        FnArg::Receiver(_) => None,
    });
    parameters.chain(arguments).collect()
}
