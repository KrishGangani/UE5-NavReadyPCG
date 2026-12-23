// P08 NavReadyPCG (showcase) - ANRShowcaseDirector.

#include "NRShowcaseDirector.h"

#include "Animation/AnimInstance.h"
#include "Animation/AnimSequence.h"
#include "Camera/CameraComponent.h"
#include "CanvasItem.h"
#include "Components/BoxComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Debug/DebugDrawService.h"
#include "Engine/Canvas.h"
#include "Engine/CollisionProfile.h"
#include "Engine/Engine.h"
#include "Engine/Font.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "HAL/PlatformProcess.h"
#include "HAL/PlatformTime.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "NavigationData.h"
#include "NavigationSystem.h"
#include "NavMesh/NavMeshBoundsVolume.h"
#include "NavReadyCellComponent.h"
#include "NavReadySubsystem.h"
#include "NRCellActor.h"
#include "NRGraphFactory.h"
#include "PCGGraph.h"
#include "PCGWorldActor.h"
#include "ProfilingDebugging/CsvProfiler.h"
#include "UObject/ConstructorHelpers.h"

#include UE_INLINE_GENERATED_CPP_BY_NAME(NRShowcaseDirector)

DEFINE_LOG_CATEGORY_STATIC(LogNRShowcase, Log, All);
CSV_DEFINE_CATEGORY(NRShowcase, true);       // this class's own game-thread time, apart from the plugin's and the engine's

namespace NRShowcase
{
	constexpr double PointSpacing = 45.0;           // cm between painted points
	constexpr double PointSize = 34.0;
	constexpr double PointHeight = 4.0;             // above the ground: the points must not fight with it for depth
	constexpr double GroundMargin = 1500.0;         // the walkable ground reaches this far beyond the cells
	constexpr double GroundThickness = 100.0;
	constexpr double NavHalfHeight = 300.0;
	constexpr double CellHalfHeight = 50.0;         // as the benchmark's cells: a 1 m tall box standing on the ground
	constexpr float GenerationRadius = 1.0e6f;      // every cell is in range: the schedule, not the camera, decides its moment
	constexpr double NavmeshTimeoutSeconds = 60.0;
	constexpr double GrowSeconds = 1.3;
	constexpr double ShrinkSeconds = 0.8;           // live take: the forest sinks before the next cycle
	constexpr double RevealSeconds = 0.5;
	constexpr double SweepSeconds = 1.1;
	constexpr double LampFade = 0.5;
	constexpr double LampHeight = 118.0;
	constexpr double LampFromTrail = 185.0;         // from the trail's centre line
	constexpr double HikerLimit = 9000.0;
	constexpr double UndergrowthHalfHeight = 60.0;  // ferns, grass, twigs, small rocks: what a live take may thin out
	constexpr int32 CustomData = 5;                 // walkable before, walkable after, distance from the middle, random, edge
	const FVector PointQueryExtent(5.0, 5.0, 20.0); // the benchmark's pocket check: finds the ground's navmesh, not the tops of props
	const FLinearColor Waiting(1.f, 0.40f, 0.03f);
	const FLinearColor Ready(0.10f, 1.f, 0.42f);
	const FLinearColor Silent(0.50f, 0.52f, 0.55f); // B0: the navmesh is right again, but nothing says so

	float Ramp(double Value)
	{
		return static_cast<float>(FMath::SmoothStep(0.0, 1.0, Value));
	}
}

ANRShowcaseDirector::ANRShowcaseDirector()
{
	PrimaryActorTick.bCanEverTick = true;
	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
	RootComponent = Camera;
	Camera->SetFieldOfView(62.f);

	Hiker = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("Hiker"));
	Hiker->SetupAttachment(RootComponent);
	Hiker->SetUsingAbsoluteLocation(true);
	Hiker->SetUsingAbsoluteRotation(true);
	Hiker->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Hiker->SetCanEverAffectNavigation(false);
	Hiker->SetVisibility(false);
	Hiker->bAffectDistanceFieldLighting = false;
}

double ANRShowcaseDirector::TrailY(double X) const
{
	return TrailSwing * FMath::Sin(X / TrailWave);
}

void ANRShowcaseDirector::BeginPlay()
{
	Super::BeginPlay();
	if (!PointsBase || !LampBase || !PostMesh || CellMeshes.IsEmpty())
	{
		UE_LOG(LogNRShowcase, Error, TEXT("The showcase director is not set up (run ue_build_scene.py)."));
		return;
	}

	NRGraphFactory::FRockFieldParams Params;
	Params.VoxelSize = FVector(Spacing, Spacing, 1000.0);
	Params.MaxOffset = FVector(Jitter, Jitter, 0.0);
	for (UStaticMesh* Mesh : CellMeshes)
	{
		Params.Meshes.Add(TSoftObjectPtr<UStaticMesh>(Mesh));
	}
	Params.bNavigationVisible = true;
	GraphB0 = NRGraphFactory::BuildRockFieldGraph(this, Params);
	Params.bNavigationVisible = false;
	GraphNR = NRGraphFactory::BuildRockFieldGraph(this, Params);

	if (UNavReadySubsystem* Subsystem = GetWorld()->GetSubsystem<UNavReadySubsystem>())
	{
		StateHandle = Subsystem->OnAnyCellStateChanged.AddUObject(this, &ANRShowcaseDirector::HandleStateChanged);
	}
	const TCHAR* CommandLine = FCommandLine::Get();
	bLive = FParse::Param(CommandLine, TEXT("NRShowcaseLive"));
	if (bLive)
	{
		FParse::Value(CommandLine, TEXT("NRShowcaseCycle="), CycleSeconds);
		FParse::Value(CommandLine, TEXT("NRShowcaseSwitch="), SwitchCycle);
		FParse::Value(CommandLine, TEXT("NRShowcasePlants="), PlantShare);
		FParse::Value(CommandLine, TEXT("NRShowcaseTrees="), TreeShare);
		FParse::Value(CommandLine, TEXT("NRShowcaseReach="), ForestReach);
		FParse::Value(CommandLine, TEXT("NRShowcaseSway="), SwayDistance);
		bUndergrowthShadows = !FParse::Param(CommandLine, TEXT("NRShowcaseNoPlantShadows"));
		CueTime = WarmupSeconds = 0.f;
		DrawHandle = UDebugDrawService::Register(TEXT("Game"), FDebugDrawDelegate::CreateUObject(this, &ANRShowcaseDirector::DrawStatus));
	}

	bGroundBuilt = GraphB0 && GraphNR && BuildGround();
	CreateCells();
	PlantScatter();

	if (WalkAnim && Hiker->GetSkeletalMeshAsset())
	{
		Hiker->PlayAnimation(WalkAnim, /*bLooping=*/true);
		if (UAnimInstance* Instance = Hiker->GetAnimInstance())
		{
			Instance->SetRootMotionMode(ERootMotionMode::IgnoreRootMotion);   // this actor moves the body, at the clip's own speed
		}
		const double Length = WalkAnim->GetPlayLength();
		WalkSpeed = WalkAnim->ExtractRootMotionFromRange(0.0, Length, FAnimExtractContext()).GetTranslation().Size2D() / Length;
	}

	UE_LOG(LogNRShowcase, Display, TEXT("%d cells, %d content entries, the hiker's walk clip moves at %.0f cm/s"), Cells.Num(), CellMeshes.Num(), WalkSpeed);
}

void ANRShowcaseDirector::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	UDebugDrawService::Unregister(DrawHandle);
	if (UNavReadySubsystem* Subsystem = GetWorld()->GetSubsystem<UNavReadySubsystem>())
	{
		Subsystem->OnAnyCellStateChanged.Remove(StateHandle);
	}
	Super::EndPlay(EndPlayReason);
}

bool ANRShowcaseDirector::BuildGround()
{
	// The same three pieces the benchmark builds its arena from (UNRBenchmarkSubsystem::BuildArena): a flat ground that
	// collides, navigation bounds from a box component, and the PCG world actor that runtime generation needs. The ground is
	// invisible: the map's own terrain is flat here and carries no collision.
	const FVector Extent(0.5 * Columns * CellSize + NRShowcase::GroundMargin, CellSize + TrailHalfWidth + FMath::Abs(TrailSwing) + NRShowcase::GroundMargin,
		0.5 * NRShowcase::GroundThickness);
	UBoxComponent* Ground = NewObject<UBoxComponent>(this, TEXT("WalkableGround"));
	Ground->SetUsingAbsoluteLocation(true);
	Ground->SetUsingAbsoluteRotation(true);
	Ground->SetCollisionProfileName(UCollisionProfile::BlockAll_ProfileName);
	Ground->SetBoxExtent(Extent, /*bUpdateOverlaps=*/false);
	Ground->bDynamicObstacle = false;       // walkable ground, not a hole in the navmesh
	Ground->SetCanEverAffectNavigation(true);
	Ground->SetupAttachment(RootComponent);
	Ground->SetWorldLocation(FVector(0.0, 0.0, -Extent.Z));
	Ground->RegisterComponent();

	FActorSpawnParameters SpawnParams;
	SpawnParams.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	ANavMeshBoundsVolume* Volume = GetWorld()->SpawnActor<ANavMeshBoundsVolume>(FVector::ZeroVector, FRotator::ZeroRotator, SpawnParams);
	UNavigationSystemV1* NavSys = FNavigationSystem::GetCurrent<UNavigationSystemV1>(GetWorld());
	if (!Volume || !NavSys)
	{
		UE_LOG(LogNRShowcase, Error, TEXT("No navigation system or bounds volume."));
		return false;
	}
	UBoxComponent* Bounds = NewObject<UBoxComponent>(Volume, TEXT("ForestExtent"));
	Bounds->SetCollisionProfileName(UCollisionProfile::NoCollision_ProfileName);
	Bounds->SetCanEverAffectNavigation(false);
	Bounds->SetBoxExtent(FVector(Extent.X, Extent.Y, NRShowcase::NavHalfHeight), /*bUpdateOverlaps=*/false);
	Bounds->SetupAttachment(Volume->GetRootComponent());
	Bounds->RegisterComponent();
	NavSys->OnNavigationBoundsUpdated(Volume);
	return GetWorld()->SpawnActor<APCGWorldActor>(APCGWorldActor::StaticClass(), FTransform::Identity, SpawnParams) != nullptr;
}

void ANRShowcaseDirector::WaitForNavmesh() const
{
	UNavigationSystemV1* NavSys = FNavigationSystem::GetCurrent<UNavigationSystemV1>(GetWorld());
	const double Start = FPlatformTime::Seconds();
	int32 IdleTicks = 0;
	FNavLocation Found;
	while (NavSys && IdleTicks < 5 && FPlatformTime::Seconds() - Start < NRShowcase::NavmeshTimeoutSeconds)
	{
		NavSys->Tick(0.02f);                 // hands out build tasks and collects finished tiles; the workers do the rest
		FPlatformProcess::Sleep(0.005f);
		const bool bIdle = !NavSys->HasDirtyAreasQueued() && !NavSys->IsNavigationBuildInProgress()
			&& NavSys->ProjectPointToNavigation(FVector(0.0, 0.0, 10.0), Found, NRShowcase::PointQueryExtent);
		IdleTicks = bIdle ? IdleTicks + 1 : 0;
	}
	UE_CLOG(IdleTicks < 5, LogNRShowcase, Error, TEXT("The bare ground's navmesh was not ready in time."));
	UE_LOG(LogNRShowcase, Display, TEXT("Trail ready: bare navmesh after %.2f s"), FPlatformTime::Seconds() - Start);
}

void ANRShowcaseDirector::CreateCells()
{
	UStaticMesh* Plane = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane"));
	FRandomStream Stream(808);
	Cells.SetNum(2 * Columns);
	for (int32 Index = 0; Index < Cells.Num(); ++Index)
	{
		// Along the trail, left and right in turn: the forest arrives in walking direction.
		FNRShowcaseCell& Cell = Cells[Index];
		const int32 Column = Index / 2;
		const double Side = Index % 2 ? 1.0 : -1.0;
		const double X = (Column - 0.5 * (Columns - 1)) * CellSize;
		const double Inner = TrailY(X) + Side * TrailHalfWidth;
		Cell.Centre = FVector(X, Inner + Side * 0.5 * CellSize, 0.0);
		Cell.Area = FBox2D(FVector2D(X - 0.5 * CellSize, FMath::Min(TrailY(X), Inner + Side * CellSize)),
			FVector2D(X + 0.5 * CellSize, FMath::Max(TrailY(X), Inner + Side * CellSize)));

		UInstancedStaticMeshComponent* Points = NewObject<UInstancedStaticMeshComponent>(this);
		Points->SetUsingAbsoluteLocation(true);
		Points->SetUsingAbsoluteRotation(true);
		Points->SetUsingAbsoluteScale(true);
		Points->SetStaticMesh(Plane);
		Points->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Points->SetCanEverAffectNavigation(false);
		Points->SetCastShadow(false);
		Points->bAffectDistanceFieldLighting = false;
		Points->SetNumCustomDataFloats(NRShowcase::CustomData);
		Points->SetupAttachment(RootComponent);
		Points->RegisterComponent();
		Cell.PointsMaterial = UMaterialInstanceDynamic::Create(PointsBase, this);
		Points->SetMaterial(0, Cell.PointsMaterial);
		Cell.Points = Points;

		const FVector2D Size = Cell.Area.GetSize();
		const FIntPoint Count(FMath::FloorToInt32(Size.X / NRShowcase::PointSpacing), FMath::FloorToInt32(Size.Y / NRShowcase::PointSpacing));
		TArray<FTransform> Transforms;
		TArray<float> Data;
		for (int32 X0 = 0; X0 < Count.X; ++X0)
		{
			for (int32 Y0 = 0; Y0 < Count.Y; ++Y0)
			{
				const FVector2D P = Cell.Area.Min + 0.5 * (Size - FVector2D(Count - 1) * NRShowcase::PointSpacing) + FVector2D(X0, Y0) * NRShowcase::PointSpacing;
				Transforms.Emplace(FRotator::ZeroRotator, FVector(P, NRShowcase::PointHeight), FVector(NRShowcase::PointSize / 100.0));
				const float Distance = static_cast<float>(FVector2D::Distance(P, Cell.Area.GetCenter()) / (0.5 * Size.Size()));
				const bool bEdge = X0 == 0 || Y0 == 0 || X0 == Count.X - 1 || Y0 == Count.Y - 1;
				Data.Append({ 1.f, 1.f, Distance, Stream.FRand(), bEdge ? 1.f : 0.f });
			}
		}
		Points->AddInstances(Transforms, /*bShouldReturnIndices=*/false, /*bWorldSpace=*/true);
		Points->SetCustomData(0, Transforms.Num() - 1, Data, /*bMarkRenderStateDirty=*/true);

		// The marker at the trail: a post with a lamp, the cell's ready signal made visible.
		const FVector Foot(X, TrailY(X) + Side * NRShowcase::LampFromTrail, 0.0);
		const auto AddPart = [this](UStaticMesh* Mesh, UMaterialInterface* Material, const FVector& Location, const FVector& Scale)
		{
			UStaticMeshComponent* Part = NewObject<UStaticMeshComponent>(this);
			Part->SetUsingAbsoluteLocation(true);
			Part->SetUsingAbsoluteRotation(true);
			Part->SetStaticMesh(Mesh);
			Part->SetMaterial(0, Material);
			Part->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			Part->SetCanEverAffectNavigation(false);
			Part->bAffectDistanceFieldLighting = false;
			Part->SetupAttachment(RootComponent);
			Part->SetWorldScale3D(Scale);
			Part->SetWorldLocation(Location);
			Part->RegisterComponent();
		};
		Cell.LampMaterial = UMaterialInstanceDynamic::Create(LampBase, this);
		AddPart(PostMesh, PostMaterial, Foot + FVector(0.0, 0.0, 52.0), FVector(0.13, 0.13, 1.06));
		AddPart(PostMesh, Cell.LampMaterial, Foot + FVector(0.0, 0.0, NRShowcase::LampHeight - 6.0), FVector(0.10, 0.10, 0.14));
		AddPart(PostMesh, PostMaterial, Foot + FVector(0.0, 0.0, NRShowcase::LampHeight + 3.0), FVector(0.17, 0.17, 0.04));

		UPointLightComponent* Light = NewObject<UPointLightComponent>(this);
		Light->SetUsingAbsoluteLocation(true);
		Light->SetMobility(EComponentMobility::Movable);
		Light->SetIntensityUnits(ELightUnits::Candelas);
		Light->SetIntensity(0.f);
		Light->SetAttenuationRadius(900.f);
		Light->SetSourceRadius(6.f);
		Light->SetCastShadows(false);
		Light->SetupAttachment(RootComponent);
		Light->SetWorldLocation(Foot + FVector(0.0, 0.0, NRShowcase::LampHeight + 16.0));
		Light->RegisterComponent();
		Cell.LampLight = Light;
	}
}

bool ANRShowcaseDirector::IsUndergrowth(const UStaticMesh* Mesh)
{
	return Mesh && Mesh->GetBounds().BoxExtent.Z < NRShowcase::UndergrowthHalfHeight;
}

void ANRShowcaseDirector::PlantScatter()
{
	int32 Total = 0;
	for (const FNRShowcaseScatter& Entry : Scatter)
	{
		UInstancedStaticMeshComponent* Plants = NewObject<UInstancedStaticMeshComponent>(this);
		Plants->SetUsingAbsoluteLocation(true);
		Plants->SetUsingAbsoluteRotation(true);
		Plants->SetUsingAbsoluteScale(true);
		Plants->SetStaticMesh(Entry.Mesh);
		Plants->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Plants->SetCanEverAffectNavigation(false);
		Plants->bAffectDistanceFieldLighting = false;
		Plants->SetWorldPositionOffsetDisableDistance(SwayDistance);
		Plants->SetupAttachment(RootComponent);
		Plants->RegisterComponent();
		TArray<FTransform> Places = Entry.Places;
		if (bLive)
		{
			// A live take may plant less, for the GPU. The places are in random order, so the first ones do.
			Places.SetNum(FMath::RoundToInt32(Places.Num() * FMath::Clamp(IsUndergrowth(Entry.Mesh) ? PlantShare : TreeShare, 0.f, 1.f)));
			Places.RemoveAll([this](const FTransform& Place) { return ForestReach > 0.f && FVector::Dist2D(Place.GetLocation(), LiveTo) > ForestReach; });
			Plants->SetCastShadow(bUndergrowthShadows || !IsUndergrowth(Entry.Mesh));
		}
		Plants->AddInstances(Places, /*bShouldReturnIndices=*/false, /*bWorldSpace=*/true);
		Total += Places.Num();
	}
	UE_LOG(LogNRShowcase, Display, TEXT("%d plants and rocks around the cells, %d meshes"), Total, Scatter.Num());
}

void ANRShowcaseDirector::Restart()
{
	for (int32 Index = 0; Index < Cells.Num(); ++Index)
	{
		FNRShowcaseCell& Cell = Cells[Index];
		if (Cell.Actor)
		{
			Cell.Actor->Destroy();       // PCG removes its content; NavReady forgets the cell in the component's EndPlay
			Cell.Actor = nullptr;
		}
		Cell.Content.Reset();
		Cell.DueTime = Index * static_cast<double>(CellInterval);
		Cell.ShownFrom = -1.0;
		Cell.bContentFound = Cell.bReady = Cell.bPointsStale = Cell.bPointsRead = Cell.bGrown = false;
		Cell.ReadyMs = 0.0;
		UpdateCell(Cell);
	}
	ScheduleTime = static_cast<double>(CueTime) - WarmupSeconds;
	bStarted = true;
	UE_LOG(LogNRShowcase, Display, TEXT("Cue %d: %s, first frame at %.2f s, warm-up %.2f s"), CueSerial, bNavReady ? TEXT("NavReady") : TEXT("B0"), CueTime, WarmupSeconds);
}

void ANRShowcaseDirector::SpawnCell(int32 Index)
{
	FNRShowcaseCell& Cell = Cells[Index];
	const FVector HalfExtent(0.5 * CellSize, 0.5 * CellSize, NRShowcase::CellHalfHeight);
	const FTransform Place(Cell.Centre + FVector(0.0, 0.0, NRShowcase::CellHalfHeight));
	// Deferred, as in the benchmark: the PCG component registers with the PCG subsystem in BeginPlay, already configured.
	ANRCellActor* Actor = GetWorld()->SpawnActorDeferred<ANRCellActor>(ANRCellActor::StaticClass(), Place, nullptr, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
	if (Actor && Actor->Configure(bNavReady ? GraphNR : GraphB0, BaseSeed * 100 + Index, HalfExtent, NRShowcase::GenerationRadius))
	{
		Cell.Actor = Actor;
		Actor->FinishSpawning(Place);
	}
	else
	{
		UE_LOG(LogNRShowcase, Error, TEXT("Cell %d could not be created."), Index);
	}
}

void ANRShowcaseDirector::HandleStateChanged(UNavReadyCellComponent* Component, ENavReadyCellState NewState)
{
	CSV_SCOPED_TIMING_STAT(NRShowcase, Director);
	FNRShowcaseCell* Cell = Cells.FindByPredicate([Component](const FNRShowcaseCell& Candidate) { return Candidate.Actor && Candidate.Actor == Component->GetOwner(); });
	if (!Cell)
	{
		return;
	}
	if (NewState == ENavReadyCellState::Generated && !Cell->bContentFound)
	{
		FindContent(*Cell);
	}
	else if (NewState == ENavReadyCellState::AIReady)
	{
		const FNavReadyCell* Record = Component->GetCell();
		Cell->bReady = true;
		Cell->ReadyMs = Record ? 1000.0 * (Record->ReadyTime - Record->GeneratedTime) : 0.0;
		LastReadyMs = Cell->ReadyMs;
		// A rock at a cell's edge also changes the neighbours' tiles: read their points again too, one cell per frame.
		for (FNRShowcaseCell& Other : Cells)
		{
			Other.bPointsStale |= Other.bReady && Other.Area.ExpandBy(NRShowcase::PointSpacing).Intersect(Cell->Area);
		}
	}
}

void ANRShowcaseDirector::FindContent(FNRShowcaseCell& Cell)
{
	TArray<UInstancedStaticMeshComponent*> Content;
	Cell.Actor->GetGeneratedComponents(Content);
	Cell.Content.Append(Content);
	for (UInstancedStaticMeshComponent* Component : Content)
	{
		// Out of the global distance field, like everything here that is scattered or moves.
		Component->bAffectDistanceFieldLighting = false;
		Component->SetCastShadow(bUndergrowthShadows || !IsUndergrowth(Component->GetStaticMesh()));
		Component->MarkRenderStateDirty();
	}
	Cell.bContentFound = true;
	// A cell that was due before the first frame shown keeps its place in the schedule; a later one starts now.
	Cell.ShownFrom = Cell.DueTime < CueTime ? Cell.DueTime : ScheduleTime;
	SetGrow(Cell, 0.f);
}

void ANRShowcaseDirector::SetGrow(FNRShowcaseCell& Cell, float Grow)
{
	// One number per component, read by the plants' material. SetMaterial with a dynamic material per slot works too, but it
	// prepares the shaders again and updates the physics materials of all instances, for every slot.
	for (UInstancedStaticMeshComponent* Component : Cell.Content)
	{
		if (IsValid(Component))
		{
			Component->SetCustomPrimitiveDataFloat(0, 1.f - Grow);
			// In a live take, grown plants far from the camera stand still. While they grow, all of them must move.
			Component->SetWorldPositionOffsetDisableDistance(bLive && Grow >= 1.f ? SwayDistance : 0);
		}
	}
}

void ANRShowcaseDirector::ReadPoints(FNRShowcaseCell& Cell)
{
	UNavigationSystemV1* NavSys = FNavigationSystem::GetCurrent<UNavigationSystemV1>(GetWorld());
	const ANavigationData* NavData = NavSys ? NavSys->GetDefaultNavDataInstance(FNavigationSystem::DontCreate) : nullptr;
	if (!NavData)
	{
		return;
	}
	const int32 Count = Cell.Points->GetInstanceCount();
	TArray<FNavigationProjectionWork> Work;
	Work.Reserve(Count);
	for (int32 Index = 0; Index < Count; ++Index)
	{
		FTransform Place;
		Cell.Points->GetInstanceTransform(Index, Place, /*bWorldSpace=*/true);
		Work.Emplace(FVector(Place.GetLocation().X, Place.GetLocation().Y, 10.0));
	}
	NavData->BatchProjectPoints(Work, NRShowcase::PointQueryExtent);
	TArray<float> Data = Cell.Points->PerInstanceSMCustomData;
	int32 Blocked = 0;
	for (int32 Index = 0; Index < Count; ++Index)
	{
		Data[Index * NRShowcase::CustomData + 1] = Work[Index].bResult ? 1.f : 0.f;
		Blocked += Work[Index].bResult ? 0 : 1;
	}
	Cell.Points->SetCustomData(0, Count - 1, Data, /*bMarkRenderStateDirty=*/true);
	if (!Cell.bPointsRead)
	{
		UE_LOG(LogNRShowcase, Display, TEXT("Cell %d ready %.1f ms after PCG finished: %d of %d points blocked"), static_cast<int32>(&Cell - Cells.GetData()), Cell.ReadyMs, Blocked, Count);
	}
	Cell.bPointsRead = true;
	Cell.bPointsStale = false;
}

void ANRShowcaseDirector::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	CSV_SCOPED_TIMING_STAT(NRShowcase, Director);
	if (!bGroundBuilt)
	{
		return;
	}
	if (LastCueSerial == MIN_int32)
	{
		WaitForNavmesh();
	}
	if (bLive)
	{
		UpdateLive(DeltaSeconds);
	}
	if (CueSerial != LastCueSerial)
	{
		LastCueSerial = CueSerial;
		Restart();
	}
	else
	{
		ScheduleTime += DeltaSeconds;
	}

	bool bRead = false;
	for (int32 Index = 0; Index < Cells.Num(); ++Index)
	{
		FNRShowcaseCell& Cell = Cells[Index];
		if (!Cell.Actor && (ScheduleTime >= Cell.DueTime || Cell.DueTime < CueTime))
		{
			SpawnCell(Index);
		}
		if (Cell.bPointsStale && !bRead)
		{
			ReadPoints(Cell);
			bRead = true;                  // one cell per frame: reading takes a few ms
		}
		UpdateCell(Cell);
	}
	UpdateHiker();
}

void ANRShowcaseDirector::UpdateCell(FNRShowcaseCell& Cell)
{
	static const FName RevealName(TEXT("Reveal")), SweepName(TEXT("Sweep")), StrengthName(TEXT("Strength")), AfterName(TEXT("AfterColor"));
	static const FName ColorName(TEXT("Color")), GlowName(TEXT("Glow")), AfterGlowName(TEXT("AfterGlow"));
	const double Age = Cell.ShownFrom >= 0.0 ? ScheduleTime - Cell.ShownFrom : -1.0;
	float Grow = NRShowcase::Ramp(Age / NRShowcase::GrowSeconds);
	const double ReadyAge = Cell.bPointsRead ? Age - HoldSeconds : -1.0;
	float Fade = 1.f;
	if (bLive)
	{
		// The cycle's end: everything sinks and dims before the forest starts again.
		Fade = 1.f - NRShowcase::Ramp((LiveTime - (LiveCycle + 1) * static_cast<double>(CycleSeconds)) / NRShowcase::ShrinkSeconds + 1.0);
		Grow = FMath::Min(Grow, Fade);
	}
	if (Cell.bContentFound && (!Cell.bGrown || Grow < 1.f))
	{
		SetGrow(Cell, Grow);
		Cell.bGrown = Grow >= 1.f;
	}

	const float Reveal = NRShowcase::Ramp(Age / NRShowcase::RevealSeconds);
	Cell.PointsMaterial->SetScalarParameterValue(RevealName, Reveal);
	Cell.PointsMaterial->SetScalarParameterValue(SweepName, 1.25f * static_cast<float>(FMath::Clamp(ReadyAge / NRShowcase::SweepSeconds, 0.0, 1.0)));
	Cell.PointsMaterial->SetScalarParameterValue(StrengthName, MarkingStrength * Fade);
	Cell.PointsMaterial->SetScalarParameterValue(AfterGlowName, bNavReady ? 1.f : 0.8f);
	Cell.PointsMaterial->SetVectorParameterValue(AfterName, bNavReady ? NRShowcase::Ready : NRShowcase::Silent);
	Cell.Points->SetVisibility(MarkingStrength * Fade > 0.f && Reveal > 0.f);

	// The lamp is the per-cell signal. B0 has none, so its lamps stay dark.
	const float ToReady = NRShowcase::Ramp(ReadyAge / NRShowcase::LampFade);
	const float Glow = bNavReady ? NRShowcase::Ramp(Age / NRShowcase::LampFade) * Fade : 0.f;
	const FLinearColor Color = FMath::Lerp(NRShowcase::Waiting, NRShowcase::Ready, ToReady);
	Cell.LampMaterial->SetScalarParameterValue(GlowName, Glow);
	Cell.LampMaterial->SetVectorParameterValue(ColorName, Color);
	Cell.LampLight->SetLightColor(Color);
	Cell.LampLight->SetIntensity(LampCandela * Glow);
}

void ANRShowcaseDirector::UpdateHiker()
{
	const double X = HikerX + WalkSpeed * (ScheduleTime - CueTime);
	const bool bShow = FMath::Abs(HikerX) < NRShowcase::HikerLimit;
	Hiker->SetVisibility(bShow);
	if (bShow)
	{
		const FVector Direction = FVector(1.0, TrailSwing / TrailWave * FMath::Cos(X / TrailWave), 0.0);
		// The mannequin's origin is between its feet and its front is +Y.
		Hiker->SetWorldLocationAndRotation(FVector(X, TrailY(X), 0.0), FRotator(0.0, Direction.Rotation().Yaw - 90.0, 0.0));
	}
}

void ANRShowcaseDirector::UpdateLive(float DeltaSeconds)
{
	LiveTime += DeltaSeconds;
	APlayerController* PlayerController = GetWorld()->GetFirstPlayerController();
	if (PlayerController && PlayerController->GetViewTarget() != this)
	{
		PlayerController->SetViewTarget(this);
	}
	const int32 Cycle = FMath::FloorToInt32(LiveTime / CycleSeconds);
	if (Cycle != LiveCycle)
	{
		LiveCycle = Cycle;
		bNavReady = Cycle >= SwitchCycle;
		CueSerial = Cycle + 1;
		LastReadyMs = 0.0;
		CSV_EVENT(NRShowcase, TEXT("Cycle_%d"), Cycle);          // where the probe starts to count
		UE_LOG(LogNRShowcase, Display, TEXT("Live: cycle %d, %s"), Cycle, bNavReady ? TEXT("NavReady") : TEXT("B0"));   // capture_gameplay.py reads its time
	}
	const double Alpha = 0.5 - 0.5 * FMath::Cos(UE_DOUBLE_TWO_PI * LiveTime / CycleSeconds);
	const FVector Location = FMath::Lerp(LiveFrom, LiveTo, Alpha);
	SetActorLocationAndRotation(Location, (LiveLook - Location).Rotation());
}

void ANRShowcaseDirector::DrawStatus(UCanvas* Canvas, APlayerController* PlayerController)
{
	// The debug canvas belongs to no world; the player controller tells which world is being drawn.
	if (!Canvas || !bStarted || (PlayerController && PlayerController->GetWorld() != GetWorld()))
	{
		return;
	}
	const float Scale = Canvas->ClipY / 1080.f;
	const auto DrawLine = [Canvas, Scale](float X, float Y, const FString& Text, const FLinearColor& Color, float Size)
	{
		FCanvasTextItem Item(FVector2D(X, Y) * Scale, FText::FromString(Text), GEngine->GetLargeFont(), Color);
		Item.Scale = FVector2D(Size * Scale);
		Item.EnableShadow(FLinearColor(0.f, 0.f, 0.f, 0.8f));
		Canvas->DrawItem(Item);
	};
	FCanvasTileItem Panel(FVector2D(36.f, 846.f) * Scale, FVector2D(700.f, 198.f) * Scale, FLinearColor(0.f, 0.f, 0.f, 0.55f));
	Panel.BlendMode = SE_BLEND_Translucent;
	Canvas->DrawItem(Panel);
	int32 Filled = 0, ReadyCells = 0;
	for (const FNRShowcaseCell& Cell : Cells)
	{
		Filled += Cell.bContentFound ? 1 : 0;
		ReadyCells += Cell.bReady ? 1 : 0;
	}
	const FLinearColor White(0.95f, 0.95f, 0.95f);
	DrawLine(60.f, 868.f, bNavReady ? TEXT("NAVREADY: EVERY CELL REPORTS WHEN IT IS READY") : TEXT("B0: CONTENT APPEARS, NO CELL SAYS IT IS READY"),
		bNavReady ? FLinearColor(0.35f, 1.f, 0.60f) : FLinearColor(1.f, 0.50f, 0.2f), 1.55f);
	DrawLine(60.f, 918.f, bNavReady ? FString::Printf(TEXT("Cells filled by PCG: %d of %d   reported ready: %d"), Filled, Cells.Num(), ReadyCells)
		: FString::Printf(TEXT("Cells filled by PCG: %d of %d   ready signal: none"), Filled, Cells.Num()), White, 1.3f);
	DrawLine(60.f, 953.f, FString::Printf(TEXT("Last cell, content done to navmesh rebuilt: %s"),
		LastReadyMs > 0.0 ? *FString::Printf(TEXT("%.0f ms (this run)"), LastReadyMs) : TEXT("waiting")), White, 1.3f);
	DrawLine(60.f, 1001.f, TEXT("The picture holds that wait for 2.2 s. Live values are illustrative; results are in the benchmark."), FLinearColor(0.8f, 0.8f, 0.8f), 1.0f);
}
