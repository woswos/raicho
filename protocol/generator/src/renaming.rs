use syn::{
    ExprClosure, FieldPat, FieldValue, FnArg, Ident, ImplItemFn, ItemFn, Macro, Member, Pat, PatIdent, Path, Signature,
    TypeParam,
    visit_mut::{self, VisitMut},
};

#[cfg(test)]
mod tests;

// Typify names generic parameters and arguments with single letters, which the naming rule forbids.
const REPLACEMENTS: [(&str, &str); 3] = [("D", "Deserializer"), ("e", "error"), ("f", "formatter")];

#[derive(Default)]
pub struct RenameShortNames {
    bound: Vec<(String, &'static str)>,
}

fn is_short(name: &str) -> bool {
    name.chars().count() == 1 && name.chars().all(char::is_alphabetic)
}

fn replacement(name: &str) -> &'static str {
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
        for name in names.into_iter().filter(|name| is_short(name)) {
            let long = replacement(&name);
            self.bound.push((name, long));
        }
        visit(self);
        self.bound.truncate(depth);
    }

    fn long_name(&self, name: &str) -> Option<&'static str> {
        self.bound
            .iter()
            .rev()
            .find(|(short, _)| short == name)
            .map(|(_, long)| *long)
    }

    // A renamed binding must not capture or shadow a name that the scope already uses.
    fn rename(&self, ident: &mut Ident) {
        let name = ident.to_string();
        if self.bound.iter().any(|(_, long)| *long == name) {
            panic!("Renaming a single-letter name to {name} would collide with the existing {name}.");
        }
        if let Some(long) = self.long_name(&name) {
            *ident = Ident::new(long, ident.span());
        }
    }

    fn declare(&self, ident: &mut Ident) {
        self.rename(ident);
        let name = ident.to_string();
        assert!(
            !is_short(&name),
            "Typify emitted the single-letter binding {name} outside a function or closure signature."
        );
    }

    fn refuse_shorthand(&self, member: &Member) {
        if let Member::Named(ident) = member
            && self.long_name(&ident.to_string()).is_some()
        {
            panic!("The rename pass cannot rewrite the field shorthand {ident}.");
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
        self.declare(&mut parameter.ident);
        visit_mut::visit_type_param_mut(self, parameter);
    }

    fn visit_pat_ident_mut(&mut self, binding: &mut PatIdent) {
        self.declare(&mut binding.ident);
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

    // Macro arguments are unparsed tokens, so a renamed binding inside one would keep its old name.
    fn visit_macro_mut(&mut self, invocation: &mut Macro) {
        assert!(
            self.bound.is_empty(),
            "The rename pass cannot rewrite a macro inside a function with single-letter parameters."
        );
        visit_mut::visit_macro_mut(self, invocation);
    }

    fn visit_field_value_mut(&mut self, field: &mut FieldValue) {
        if field.colon_token.is_none() {
            self.refuse_shorthand(&field.member);
        }
        visit_mut::visit_field_value_mut(self, field);
    }

    fn visit_field_pat_mut(&mut self, field: &mut FieldPat) {
        if field.colon_token.is_none() {
            self.refuse_shorthand(&field.member);
        }
        visit_mut::visit_field_pat_mut(self, field);
    }
}
