use syn::{
    ExprClosure, FnArg, Ident, ImplItemFn, ItemFn, Pat, PatIdent, Path, Signature, TypeParam,
    visit_mut::{self, VisitMut},
};

// Typify names generic parameters and arguments with single letters, which the naming rule forbids.
const REPLACEMENTS: [(&str, &str); 3] = [("D", "Deserializer"), ("e", "error"), ("f", "formatter")];

/// Renames the single-letter parameters a function or closure declares, and their uses in its body.
#[derive(Default)]
pub struct RenameShortNames {
    bound: Vec<String>,
}

fn replacement(name: &str) -> Option<&'static str> {
    if name.chars().count() != 1 || !name.chars().all(char::is_alphabetic) {
        return None;
    }
    let found = REPLACEMENTS.iter().find(|(short, _)| *short == name);
    Some(
        found
            .unwrap_or_else(|| panic!("Typify emitted the single-letter name {name}, which needs a replacement."))
            .1,
    )
}

fn pattern_name(pattern: &Pat) -> Option<String> {
    match pattern {
        Pat::Ident(binding) => Some(binding.ident.to_string()),
        Pat::Type(typed) => pattern_name(&typed.pat),
        _ => None,
    }
}

fn signature_names(signature: &Signature) -> Vec<String> {
    let parameters = signature
        .generics
        .type_params()
        .map(|parameter| parameter.ident.to_string());
    let arguments = signature.inputs.iter().filter_map(|input| match input {
        FnArg::Typed(typed) => pattern_name(&typed.pat),
        FnArg::Receiver(_) => None,
    });
    parameters.chain(arguments).collect()
}

impl RenameShortNames {
    fn within(&mut self, names: Vec<String>, visit: impl FnOnce(&mut Self)) {
        let depth = self.bound.len();
        self.bound
            .extend(names.into_iter().filter(|name| replacement(name).is_some()));
        visit(self);
        self.bound.truncate(depth);
    }

    fn rename(&self, ident: &mut Ident) {
        let name = ident.to_string();
        if self.bound.contains(&name) {
            let long = replacement(&name).expect("Only replaceable names are bound.");
            *ident = Ident::new(long, ident.span());
        }
    }
}

impl VisitMut for RenameShortNames {
    fn visit_impl_item_fn_mut(&mut self, function: &mut ImplItemFn) {
        self.within(signature_names(&function.sig), |visitor| {
            visit_mut::visit_impl_item_fn_mut(visitor, function);
        });
    }

    fn visit_item_fn_mut(&mut self, function: &mut ItemFn) {
        self.within(signature_names(&function.sig), |visitor| {
            visit_mut::visit_item_fn_mut(visitor, function);
        });
    }

    fn visit_expr_closure_mut(&mut self, closure: &mut ExprClosure) {
        let names = closure.inputs.iter().filter_map(pattern_name).collect();
        self.within(names, |visitor| visit_mut::visit_expr_closure_mut(visitor, closure));
    }

    fn visit_type_param_mut(&mut self, parameter: &mut TypeParam) {
        self.rename(&mut parameter.ident);
        visit_mut::visit_type_param_mut(self, parameter);
    }

    fn visit_pat_ident_mut(&mut self, binding: &mut PatIdent) {
        self.rename(&mut binding.ident);
        visit_mut::visit_pat_ident_mut(self, binding);
    }

    // Only a path's first segment can name a local binding, so `Self::D` stays a variant.
    fn visit_path_mut(&mut self, path: &mut Path) {
        if path.leading_colon.is_none()
            && let Some(first) = path.segments.first_mut()
        {
            self.rename(&mut first.ident);
        }
        visit_mut::visit_path_mut(self, path);
    }
}

#[cfg(test)]
mod tests {
    use super::RenameShortNames;
    use syn::visit_mut::VisitMut;

    // Line wrapping depends on the new name lengths, so the comparison ignores whitespace.
    fn renamed(mut syntax: syn::File) -> String {
        RenameShortNames::default().visit_file_mut(&mut syntax);
        prettyplease::unparse(&syntax)
            .chars()
            .filter(|character| !character.is_whitespace())
            .collect()
    }

    #[test]
    fn single_letter_parameters_and_their_uses_get_full_names() {
        let source = renamed(syn::parse_quote! {
            impl Kind {
                fn deserialize<D>(deserializer: D) -> Result<Self, D::Error>
                where
                    D: ::serde::Deserializer<'de>,
                {
                    parse(deserializer).map_err(|e: Failure| <D::Error as Custom>::custom(e.to_string()))
                }
                fn fmt(&self, f: &mut Formatter<'_>) -> Result {
                    match self {
                        Self::D => f.write_str("d"),
                    }
                }
            }
        });
        for expected in [
            "fndeserialize<Deserializer>(deserializer:Deserializer",
            "Deserializer:::serde::Deserializer<'de>",
            "|error:Failure|<Deserializer::ErrorasCustom>::custom(error.to_string()",
            "fnfmt(&self,formatter:&mutFormatter<'_>)",
            "Self::D=>formatter.write_str(\"d\")",
        ] {
            assert!(source.contains(expected), "{expected} is missing from {source}");
        }
    }

    #[test]
    #[should_panic(expected = "single-letter name T")]
    fn an_unknown_single_letter_name_stops_generation() {
        renamed(syn::parse_quote! {
            fn identity<T>(value: T) -> T { value }
        });
    }
}
