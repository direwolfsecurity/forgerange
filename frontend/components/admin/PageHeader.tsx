// components/admin/PageHeader.tsx

export default function PageHeader({ title }: { title: string }) {
  return (
    <div className="border-b border-gray-800 pb-4 mb-6">
      <h1 className="text-3xl font-bold text-green-400">{title}</h1>
    </div>
  );
}

