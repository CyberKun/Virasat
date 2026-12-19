import { FamilyBook } from "../components/FamilyBook";
import { Link } from "../lib/router";
import { useObjectUrl, useSession } from "../lib/session";

/** /recipe: the recipe built from the video uploaded in this tab. */
export function RecipePage() {
  const { upload } = useSession();
  const videoUrl = useObjectUrl(upload?.file);

  if (!upload) {
    return (
      <div className="wrap page-state">
        <div className="empty">
          <h1 className="h2">No recipe in this tab yet</h1>
          <p className="lede lede--narrow">
            A recipe made from a video lasts only for the tab it was made in. Create a new one, or open a copy you
            saved in My cookbook.
          </p>
          <div className="cta-row cta-row--center">
            <Link to="/upload" className="btn btn--primary">
              Create a recipe
            </Link>
            <Link to="/vault" className="btn btn--secondary">
              Open My cookbook
            </Link>
          </div>
        </div>
      </div>
    );
  }
  // The object URL is created in an effect; wait one frame for it so the player
  // and evidence panel start in their video state.
  if (!videoUrl) return null;
  // Keyed by upload so a new clip never inherits the previous step, notes or check.
  return <FamilyBook key={upload.id} source="upload" recipe={upload.recipe} videoUrl={videoUrl} notesKey={`upload:${upload.id}`} />;
}
