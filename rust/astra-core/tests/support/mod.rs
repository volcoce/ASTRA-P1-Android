// Fallible test assertions preserve exact PartialEq semantics and diagnostic
// context without panicking in functions returning Result.
macro_rules! check {
    ($condition:expr $(,)?) => {
        if !$condition {
            return Err(format!("assertion failed: {}", stringify!($condition)).into());
        }
    };
    ($condition:expr, $($message:tt)+) => {
        if !$condition {
            return Err(format!(
                "assertion failed: {}: {}",
                stringify!($condition),
                format_args!($($message)+)
            ).into());
        }
    };
}

macro_rules! check_eq {
    ($left:expr, $right:expr $(,)?) => {
        match (&$left, &$right) {
            (left, right) => {
                if !PartialEq::eq(left, right) {
                    return Err(format!(
                        "assertion failed: {} == {} (left: {left:?}, right: {right:?})",
                        stringify!($left), stringify!($right)
                    ).into());
                }
            }
        }
    };
    ($left:expr, $right:expr, $($message:tt)+) => {
        match (&$left, &$right) {
            (left, right) => {
                if !PartialEq::eq(left, right) {
                    return Err(format!(
                        "assertion failed: {} == {} (left: {left:?}, right: {right:?}): {}",
                        stringify!($left), stringify!($right), format_args!($($message)+)
                    ).into());
                }
            }
        }
    };
}
