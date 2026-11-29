import { DistrictAssessmentWorkspace } from "./DistrictAssessmentWorkspace";
import { PageHeading } from "./AppUI";

export function AssessmentCreatePage() {
  return (
    <>
      <PageHeading
        title="Create assessment"
        description="Statewide assessment across all 75 Uttar Pradesh districts combining Open-Meteo spatial weather with WorldPop Global2 R2025A demographics."
      />
      <DistrictAssessmentWorkspace />
    </>
  );
}
