import { useCallback, useEffect, useState } from "react";
import type { Recipe } from "../lib/api";
import { illustratedRecipe } from "../lib/illustration";
import { isAbort, messageOf } from "../lib/api";
import { RecipeView, SAMPLE_CHECK_STEP } from "../components/RecipeView";
import { Link } from "../lib/router";

type State = { kind: "loading" } | { kind: "error"; message: string } | { kind: "ready"; recipe: Recipe };

/** /demo: the hand-written sample, opened at the sugar checkpoint. */
export function DemoPage() {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  const retry = useCallback(() => setAttempt((a) => a + 1), []);

  useEffect(() => {
    const ctrl = new AbortController();
    setState({ kind: "loading" });
    illustratedRecipe(ctrl.signal)
      .then((recipe) => setState({ kind: "ready", recipe }))
      .catch((err) => {
        if (!isAbort(err)) setState({ kind: "error", message: messageOf(err) });
      });
    return () => ctrl.abort();
  }, [attempt]);

  if (state.kind === "loading") {
    return (
      <div className="wrap page-state" role="status">
        <span className="spinner" aria-hidden="true" /> Opening the sample recipe…
      </div>
    );
  }
  if (state.kind === "error") {
    return (
      <div className="wrap page-state">
        <div className="alert" role="alert">
          <h1 className="h3">The sample didn’t load</h1>
          <p>{state.message}</p>
          <p className="fineprint">
            Refresh the page to reload the bundled example.
          </p>
          <div className="cta-row">
            <button type="button" className="btn btn--primary" onClick={retry}>
              Try again
            </button>
            <Link to="/" className="btn btn--secondary">
              Back to home
            </Link>
          </div>
        </div>
      </div>
    );
  }
  return (
    <RecipeView
      recipe={state.recipe}
      initialStepId={SAMPLE_CHECK_STEP}
      notesKey="demo:halwa"
      subtitle="Gajar ka halwa · an illustrated walkthrough"
    />
  );
}
