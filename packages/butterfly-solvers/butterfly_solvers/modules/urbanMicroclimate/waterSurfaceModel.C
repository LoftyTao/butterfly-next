/*---------------------------------------------------------------------------*\
  =========                 |
  \\      /  F ield         | OpenFOAM: The Open Source CFD Toolbox
   \\    /   O peration     | Website:  https://openfoam.org
    \\  /    A nd           |
     \\/     M anipulation  |
\*---------------------------------------------------------------------------*/

#include "waterSurfaceModel.H"
#include "Time.H"
#include "solarLoadMapModel.H"

Foam::solvers::waterSurfaceModel::waterSurfaceModel(const fvMesh& mesh)
:
    mesh_(mesh),
    modelType_("none"),
    patchIds_(),
    temperatures_(),
    humidityRatios_(),
    depths_(),
    active_(false),
    lastHeatStorageTimeIndex_(-1),
    heatStorageLogged_(false)
{
    IOobject io
    (
        "waterSurfaceProperties",
        mesh_.time().constant(),
        mesh_,
        IOobject::READ_IF_PRESENT,
        IOobject::NO_WRITE,
        false
    );

    if (!io.headerOk())
    {
        Info<< "Water surface model not active: waterSurfaceProperties "
            << "not found" << endl;
        return;
    }

    IOdictionary dict(io);
    dict.lookup("waterSurfaceModel") >> modelType_;

    if (modelType_ == "none")
    {
        Info<< "Selecting waterSurfaceModel none" << endl;
        return;
    }

    if (modelType_ != "fixedTemperature" && modelType_ != "mixedLayer")
    {
        FatalErrorInFunction
            << "Unknown waterSurfaceModel type "
            << modelType_ << nl << nl
            << "Valid waterSurfaceModel types are: none fixedTemperature mixedLayer"
            << exit(FatalError);
    }

    readSurfaces(dict.subDict("surfaces"));
    active_ = patchIds_.size() > 0;

    Info<< "Selecting waterSurfaceModel " << modelType_
        << " with " << patchIds_.size() << " patch mapping(s)" << endl;

    if (active_)
    {
        Info<< "Applying waterSurfaceModel humidityRatio with "
            << patchIds_.size() << " patch mapping(s)" << endl;
    }
}


Foam::solvers::waterSurfaceModel::~waterSurfaceModel()
{}


bool Foam::solvers::waterSurfaceModel::active() const
{
    return active_;
}


const Foam::word& Foam::solvers::waterSurfaceModel::modelType() const
{
    return modelType_;
}


void Foam::solvers::waterSurfaceModel::correct
(
    volScalarField& T,
    const solarLoadMapModel& solarLoadMap
)
{
    if (!active_)
    {
        return;
    }

    if (modelType_ == "mixedLayer")
    {
        updateMixedLayerTemperature(solarLoadMap);
    }

    forAll(patchIds_, i)
    {
        fvPatchField<scalar>& patchT = T.boundaryFieldRef()[patchIds_[i]];
        patchT == scalarField(patchT.size(), temperatures_[i]);
    }
}


void Foam::solvers::waterSurfaceModel::correctMoisture(volScalarField& w) const
{
    if (!active_)
    {
        return;
    }

    forAll(patchIds_, i)
    {
        fvPatchField<scalar>& patchW = w.boundaryFieldRef()[patchIds_[i]];
        patchW == scalarField(patchW.size(), humidityRatios_[i]);
    }
}


void Foam::solvers::waterSurfaceModel::readSurfaces
(
    const dictionary& surfacesDict
)
{
    const wordList surfaceNames(surfacesDict.toc());

    forAll(surfaceNames, surfacei)
    {
        const dictionary& surfaceDict =
            surfacesDict.subDict(surfaceNames[surfacei]);
        const wordList patchNames(surfaceDict.lookup("patches"));
        const scalar temperature =
            surfaceDict.lookupOrDefault<scalar>("temperature", 295);
        const scalar humidityRatio =
            surfaceDict.lookupOrDefault<scalar>("humidityRatio", 0.008);
        const scalar depth = surfaceDict.lookupOrDefault<scalar>("depth", 0.5);

        if (humidityRatio < 0)
        {
            FatalErrorInFunction
                << "waterSurfaceProperties humidityRatio must be non-negative "
                << "for surface " << surfaceNames[surfacei]
                << exit(FatalError);
        }

        if (depth <= 0)
        {
            FatalErrorInFunction
                << "waterSurfaceProperties depth must be positive for surface "
                << surfaceNames[surfacei]
                << exit(FatalError);
        }

        forAll(patchNames, patchi)
        {
            const label boundaryPatchi =
                mesh_.boundaryMesh().findIndex(patchNames[patchi]);

            if (boundaryPatchi == -1)
            {
                FatalErrorInFunction
                    << "waterSurfaceProperties references missing patch "
                    << patchNames[patchi] << " for surface "
                    << surfaceNames[surfacei]
                    << exit(FatalError);
            }

            patchIds_.append(boundaryPatchi);
            temperatures_.append(temperature);
            humidityRatios_.append(humidityRatio);
            depths_.append(depth);
        }
    }
}


void Foam::solvers::waterSurfaceModel::updateMixedLayerTemperature
(
    const solarLoadMapModel& solarLoadMap
)
{
    const label timeIndex = mesh_.time().timeIndex();
    if (lastHeatStorageTimeIndex_ == timeIndex)
    {
        return;
    }
    lastHeatStorageTimeIndex_ = timeIndex;

    const scalar rhoWater = 998.2;
    const scalar cpWater = 4182;
    const scalar shortwaveAbsorptance = 0.7;
    const scalar deltaT = max(mesh_.time().deltaTValue(), scalar(0));
    scalar totalAbsorbedPower = 0;
    scalar totalHeatCapacity = 0;
    scalar totalEnergy = 0;

    forAll(patchIds_, i)
    {
        const fvPatch& patch = mesh_.boundary()[patchIds_[i]];
        const scalar area = gSum(patch.magSf());

        if (area <= SMALL)
        {
            continue;
        }

        const scalar absorbedPower =
            shortwaveAbsorptance*solarLoadMap.patchFlux(patchIds_[i])*area;
        const scalar heatCapacity = rhoWater*cpWater*depths_[i]*area;
        const scalar temperatureDelta =
            absorbedPower*deltaT/max(heatCapacity, VSMALL);

        temperatures_[i] += temperatureDelta;
        totalAbsorbedPower += absorbedPower;
        totalHeatCapacity += heatCapacity;
        totalEnergy += absorbedPower*deltaT;
    }

    if (!heatStorageLogged_)
    {
        const scalar meanTemperatureDelta =
            totalEnergy/max(totalHeatCapacity, VSMALL);
        Info<< "Applying waterSurfaceModel mixedLayer heat storage with "
            << "absorbed power " << totalAbsorbedPower
            << " W and mean temperature delta " << meanTemperatureDelta
            << " K" << endl;
        heatStorageLogged_ = true;
    }
}


// ************************************************************************* //
