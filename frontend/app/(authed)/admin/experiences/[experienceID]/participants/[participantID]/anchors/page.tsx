import AnchorInspectionClient from "./AnchorInspectionClient";

interface PageProps {
  params: Promise<{
    experienceID?: string;
    participantID?: string;
  }>;
}

export default async function Page({ params }: PageProps) {
  const { experienceID, participantID } = await params;

  // Dev / HMR safe
  if (!experienceID || !participantID) {
    return null;
  }

  return (
    <AnchorInspectionClient
      experienceID={experienceID}
      participantID={participantID}
    />
  );
}
