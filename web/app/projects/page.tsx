import { PageHeader } from "@/components/ui";
import { ProjectGrid } from "@/components/ProjectGrid";

export default function ProjectsPage() {
  return (
    <div className="mx-auto max-w-6xl p-4 sm:p-6 md:p-10">
      <PageHeader title="Projects" sub="Every video you have processed." />
      <ProjectGrid />
    </div>
  );
}
